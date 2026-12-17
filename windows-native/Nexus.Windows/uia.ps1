param([Parameter(Mandatory=$true)][long]$Handle)
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$request=[Console]::ReadLine() | ConvertFrom-Json
$walker=[Windows.Automation.TreeWalker]::ControlViewWalker
$clock=[Diagnostics.Stopwatch]::StartNew()
$patterns=@{
    Invoke=[Windows.Automation.InvokePattern]::Pattern
    Value=[Windows.Automation.ValuePattern]::Pattern
    Text=[Windows.Automation.TextPattern]::Pattern
    ExpandCollapse=[Windows.Automation.ExpandCollapsePattern]::Pattern
    SelectionItem=[Windows.Automation.SelectionItemPattern]::Pattern
    Scroll=[Windows.Automation.ScrollPattern]::Pattern
    ScrollItem=[Windows.Automation.ScrollItemPattern]::Pattern
}
$treeCache=[Windows.Automation.CacheRequest]::new()
foreach ($property in @(
    [Windows.Automation.AutomationElement]::ProcessIdProperty,
    [Windows.Automation.AutomationElement]::NameProperty,
    [Windows.Automation.AutomationElement]::AutomationIdProperty,
    [Windows.Automation.AutomationElement]::ControlTypeProperty,
    [Windows.Automation.AutomationElement]::IsPasswordProperty,
    [Windows.Automation.AutomationElement]::IsEnabledProperty,
    [Windows.Automation.AutomationElement]::HasKeyboardFocusProperty,
    [Windows.Automation.SelectionItemPattern]::IsSelectedProperty
)) { $treeCache.Add($property) }
foreach ($pattern in $patterns.Values) { $treeCache.Add($pattern) }
$nodes=[Collections.Generic.List[object]]::new()
$issued=$false
$fallback=$false
$submissionAttempted=$false
$stage='lookup'
function Root {
    if (!$script:rootElement) {
        for ($attempt=0; $attempt -lt 3; $attempt++) {
            try { $script:rootElement=[Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Handle);break }
            catch { if ($attempt -eq 2) { throw }; Start-Sleep -Milliseconds 120 }
        }
    }
    $info=$script:rootElement.Current
    $processId=$info.ProcessId
    $nativeHandle=$info.NativeWindowHandle
    $stamp=[Diagnostics.Process]::GetProcessById($processId).StartTime.ToUniversalTime().Ticks.ToString()
    if ($nativeHandle -ne $Handle -or ($request.pid -and $processId -ne $request.pid) -or
        ($request.stamp -and $stamp -cne $request.stamp)) { throw 'Window identity changed.' }
    if (!$script:identity) {
        $script:identity=@{pid=$processId;window=$nativeHandle;stamp=$stamp;class_name=$info.ClassName;control_type=$info.ControlType.ProgrammaticName}
    }
    return $script:rootElement
}
function Pattern($element,$kind) {
    $value=$null
    if ($element.TryGetCurrentPattern($patterns[$kind],[ref]$value)) { return $value }
}
function Walk($element,[int]$depth,[int]$parent) {
    if ($nodes.Count -ge $request.max_nodes -or $clock.ElapsedMilliseconds -ge $script:deadline) {
        $script:truncated=$true
        return
    }
    try {
        $info=$element.Cached
        if ($info.ProcessId -ne $identity.pid) { return }
        $index=$nodes.Count
        $record=@{
            index=$index;parent=$parent;depth=$depth;role=$info.ControlType.ProgrammaticName.Substring(12)
            protected=$info.IsPassword;enabled=$info.IsEnabled;focused=$info.HasKeyboardFocus
            name='';automation_id='';patterns=@()
        }
        if (!$info.IsPassword) {
            $record.name=$info.Name
            $record.automation_id=$info.AutomationId
            $record.patterns=@(
                foreach ($key in $patterns.Keys) {
                    $cached=$null
                    if ($element.TryGetCachedPattern($patterns[$key],[ref]$cached)) {
                        $key
                        if ($key -eq 'SelectionItem') { $record.selected=$cached.Cached.IsSelected }
                    }
                }
            )
        }
        $nodes.Add(@{record=$record;element=$element})
        if ($info.IsPassword -or ($request.operation -eq 'navigate' -and $record.role -eq 'Document')) { return }
        $child=$walker.GetFirstChild($element,$treeCache)
        while ($null -ne $child) {
            if ($depth -ge $request.max_depth -or $nodes.Count -ge $request.max_nodes -or
                $clock.ElapsedMilliseconds -ge $script:deadline) { $script:truncated=$true;break }
            Walk $child ($depth+1) $index
            $child=$walker.GetNextSibling($child,$treeCache)
        }
    } catch [Windows.Automation.ElementNotAvailableException] { $script:truncated=$true }
}
function Snapshot {
    $nodes.Clear()
    $script:truncated=$false
    $script:deadline=$clock.ElapsedMilliseconds+$request.budget_ms
    Walk ((Root).GetUpdatedCache($treeCache)) 0 -1
}
function Test-Control($current,$selector) {
    return ((!$selector.role -or $current.ControlType.ProgrammaticName -ceq ('ControlType.'+$selector.role)) -and
            (!$selector.name -or $current.Name -ceq $selector.name) -and
            (!$selector.automation_id -or $current.AutomationId -ceq $selector.automation_id))
}
function Find-Control($selector,$owner=$null) {
    $root=Root
    if ($owner) { $root=$owner }
    $elementType=[Windows.Automation.AutomationElement]
    if ($selector.automation_id) {
        $condition=[Windows.Automation.PropertyCondition]::new($elementType::AutomationIdProperty,$selector.automation_id)
    } elseif ($selector.name) {
        $condition=[Windows.Automation.PropertyCondition]::new($elementType::NameProperty,$selector.name)
    } else {
        $field=[Windows.Automation.ControlType].GetField($selector.role)
        if (!$field) { throw 'Unknown control role.' }
        $condition=[Windows.Automation.PropertyCondition]::new($elementType::ControlTypeProperty,$field.GetValue($null))
    }
    $found=$root.FindAll([Windows.Automation.TreeScope]::Descendants,$condition)
    if ($found.Count -gt $request.max_nodes) { throw 'Control lookup exceeded its candidate budget.' }
    $matches=@(foreach ($element in $found) {
        $current=$element.Current
        if ($current.IsPassword -or $current.ProcessId -ne $identity.pid -or !(Test-Control $current $selector)) { continue }
        if ($owner) {
            $item=Pattern $element SelectionItem
            if (!$item -or ![Windows.Automation.Automation]::Compare($item.Current.SelectionContainer,$owner)) { continue }
        }
        $ancestorMatch=!$selector.ancestor
        $eligible=$true
        $parent=$walker.GetParent($element)
        $inWindow=$false
        for ($depth=0; $parent -and $depth -lt $request.max_depth; $depth++) {
            $info=$parent.Current
            if ($info.IsPassword -or ($request.operation -eq 'navigate' -and
                $info.ControlType -eq [Windows.Automation.ControlType]::Document)) { $eligible=$false;break }
            if ($selector.ancestor -and (Test-Control $info $selector.ancestor)) { $ancestorMatch=$true }
            if ([Windows.Automation.Automation]::Compare($root,$parent)) { $inWindow=$true;break }
            $parent=$walker.GetParent($parent)
        }
        if ($eligible -and $ancestorMatch -and $inWindow) { $element }
    })
    if ($owner -and $matches.Count -gt 1) {
        $matches=@($matches | Group-Object { $_.GetRuntimeId() -join ',' } | ForEach-Object { $_.Group[0] })
    }
    if (!$matches.Count) { throw 'Control was not found.' }
    if ($matches.Count -ne 1) { throw 'Control selector matched multiple elements.' }
    if (!$matches[0].Current.IsEnabled) { throw 'Target control is disabled.' }
    return $matches[0]
}
function Read-Text($element) {
    if ($element.Current.IsPassword) { throw 'Protected control.' }
    $value=Pattern $element Value
    if ($value) { return $value.Current.Value }
    $text=Pattern $element Text
    if (!$text) { throw 'A readable text pattern is unavailable.' }
    return $text.DocumentRange.GetText(4096)
}
function Verify([scriptblock]$check,[int]$milliseconds=1500) {
    $until=$clock.ElapsedMilliseconds+$milliseconds
    do {
        $null=Root
        if (& $check) { return $true }
        Start-Sleep -Milliseconds 75
    } while ($clock.ElapsedMilliseconds -lt $until)
    return $false
}
function Confirm-Page($target) {
    $expected=[uri]$request.text
    $state=@{result='unverified'}
    $null=Verify {
        $root=$script:rootElement
        $title=[string]$root.Current.Name
        try { $address=Read-Text $target } catch {
            try { $address=Read-Text (Find-Control $request.selector) } catch { return $false }
        }
        if ($address -notmatch '^https?://') { $address=$expected.Scheme+'://'+$address }
        $current=$null
        if (![uri]::TryCreate($address,[UriKind]::Absolute,[ref]$current)) { return $false }
        if ($expected.Host -eq 'www.google.com' -and $current.Host -eq 'consent.google.com') {
            $state.result='blocked'
            return $true
        }
        $matchingHost=$current.Host -eq $expected.Host -or ($expected.Host -eq 'www.google.com' -and $current.Host -eq 'google.com')
        if (!$matchingHost -or
            $current.Scheme -ne $expected.Scheme -or $current.Port -ne $expected.Port) {
            return $false
        }
        if ($current.AbsolutePath -like '/sorry*' -or $title -match 'unusual traffic|Access Denied|Just a moment|Privacy error') {
            $state.result='blocked'
            return $true
        }
        $query=[regex]::Match($current.Query,'(?:[?&])q=([^&]*)').Groups[1].Value
        $wanted=[regex]::Match($expected.Query,'(?:[?&])q=([^&]*)').Groups[1].Value
        if ($current.AbsolutePath -eq $expected.AbsolutePath -and
            [uri]::UnescapeDataString($query.Replace('+',' ')) -ceq [uri]::UnescapeDataString($wanted.Replace('+',' '))) {
            $marker=if ($expected.IsLoopback) {'Nexus Search Results'} else {'Google Search'}
            if ($title.Contains($marker)) { $state.result='verified';return $true }
            if ($title -match '^No internet|^This site can.t be reached') { $state.result='offline';return $true }
            $document=$root.FindFirst([Windows.Automation.TreeScope]::Descendants,
                [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ControlTypeProperty,
                    [Windows.Automation.ControlType]::Document))
            $documentName=if ($document) { [string]$document.Current.Name } else { '' }
            if ($documentName.Contains($marker)) {
                $state.result='verified'
                return $true
            }
            if ($documentName -match 'can.t be reached|no internet|not connected') {
                $state.result='offline'
                return $true
            }
            if ($document) {
                $message="This site can$([char]0x2019)t be reached"
                $offline=[Windows.Automation.OrCondition]::new(
                    [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$message),
                    [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'No internet'))
                if ($document.FindFirst([Windows.Automation.TreeScope]::Descendants,$offline)) {
                    $state.result='offline'
                    return $true
                }
            }
        }
        return $false
    } 9000
    return $state.result
}
function Confirm-Focus($element,[bool]$requestFocus=$true) {
    if (!('NexusKeyboard' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'NexusKeyboard.cs') }
    if ([NexusKeyboard]::GetForegroundWindow().ToInt64() -ne $Handle) { throw 'Target window lost foreground focus.' }
    if ($requestFocus) { $element.SetFocus() }
    $null=Root
    $focused=[Windows.Automation.AutomationElement]::FocusedElement
    if ([NexusKeyboard]::GetForegroundWindow().ToInt64() -ne $Handle -or !$element.Current.IsEnabled -or
        $element.Current.IsPassword -or ![Windows.Automation.Automation]::Compare($element,$focused)) {
        throw 'Target control lost focus.'
    }
}
function Activate-Window($target) {
    if (!('NexusKeyboard' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'NexusKeyboard.cs') }
    if ([NexusKeyboard]::GetForegroundWindow().ToInt64() -ne $Handle) {
        $null=[NexusKeyboard]::SetForegroundWindow([IntPtr]$Handle)
        if ([NexusKeyboard]::GetForegroundWindow().ToInt64() -ne $Handle) { $target.SetFocus() }
    }
}
function Keyboard($element,[string]$text,[bool]$enter) {
    if ($enter -and (Read-Text $element) -cne $request.text) { throw 'Address bar contents changed before submission.' }
    Confirm-Focus $element (!$enter)
    $script:issued=$true
    $script:fallback=$true
    if ($enter) { $script:submissionAttempted=$true }
    [NexusKeyboard]::Send([IntPtr]$Handle,$text,$enter)
}
function Write-Text($element,[string]$text) {
    $value=Pattern $element Value
    if ($value -and !$value.Current.IsReadOnly) {
        $script:issued=$true
        $value.SetValue($text)
    } elseif ($request.keyboard -and (Pattern $element Text) -and (Read-Text $element).TrimEnd([char]13,[char]10) -ceq '') {
        Keyboard $element $text $false
    } else { throw 'The target has no writable value pattern.' }
}
try {
    $root=Root
    if (!$request -or $request.operation -eq 'inspect') { $result=$identity }
    elseif ($request.operation -eq 'tree') {
        Snapshot
        $null=Root
        $result=@{identity=$identity;nodes=@($nodes | ForEach-Object {$_.record});truncated=$truncated;elapsed_ms=$clock.Elapsed.TotalMilliseconds}
    } elseif ($request.operation -eq 'find') {
        $target=Find-Control $request.selector
        $info=$target.Current
        $result=@{status='found';role=$info.ControlType.ProgrammaticName.Substring(12);name=$info.Name
            automation_id=$info.AutomationId;focused=$info.HasKeyboardFocus;elapsed_ms=$clock.Elapsed.TotalMilliseconds}
    } else {
        $target=Find-Control $request.selector
        $lookup=$clock.Elapsed.TotalMilliseconds
        $null=Root
        if (!$target.Current.IsEnabled -or $target.Current.IsPassword -or $target.Current.ProcessId -ne $identity.pid) {
            throw 'Target control changed.'
        }
        $stage='mutation'
        $check=$null
        switch ($request.operation) {
            'write' {
                if ($request.blank_only -and (Read-Text $target).TrimEnd([char]13,[char]10) -cne '') { throw 'The editor is not blank.' }
                Write-Text $target $request.text
                $check={ (Read-Text $target).TrimEnd([char]13,[char]10) -ceq $request.text }
            }
            'invoke' {
                if ($request.expected) {
                    $alreadyPresent=$false
                    try { $null=Find-Control $request.expected; $alreadyPresent=$true } catch {
                        if ($_.Exception.Message -ne 'Control was not found.') { throw }
                    }
                    if ($alreadyPresent) { throw 'The expected effect is already present.' }
                    $target=Find-Control $request.selector
                }
                $pattern=Pattern $target Invoke
                if (!$pattern) { throw 'Invoke pattern is unavailable.' }
                $beforeName=$target.Current.Name
                $beforeEnabled=$target.Current.IsEnabled
                $beforeWindow=$root.Current.Name
                $issued=$true
                $pattern.Invoke()
                if ($request.expected) { $check={try { $null=Find-Control $request.expected; $true } catch { $false }} }
                else {
                    $check={
                        try {
                            $target.Current.Name -cne $beforeName -or $target.Current.IsEnabled -ne $beforeEnabled -or
                                $root.Current.Name -cne $beforeWindow
                        } catch [System.Windows.Automation.ElementNotAvailableException] { $true }
                    }
                }
            }
            'select' {
                $pattern=Pattern $target ExpandCollapse
                if (!$pattern) { throw 'ExpandCollapse pattern is unavailable.' }
                $issued=$true
                $pattern.Expand()
                $option=$null
                $until=$clock.ElapsedMilliseconds+1300
                do {
                    try { $option=Find-Control $request.option $target;break } catch {
                        if ($_.Exception.Message -ne 'Control was not found.') { throw }
                        Start-Sleep -Milliseconds 90
                    }
                } while ($clock.ElapsedMilliseconds -lt $until)
                if (!$option) { throw 'Dropdown option did not appear in the selected control.' }
                $selection=Pattern $option SelectionItem
                if (!$selection -or ![Windows.Automation.Automation]::Compare($selection.Current.SelectionContainer,$target)) {
                    throw 'The option does not belong to the selected dropdown.'
                }
                $selection.Select()
                $check={ $selection.Current.IsSelected }
            }
            'scroll' {
                $pattern=Pattern $target Scroll
                if (!$pattern -or !$pattern.Current.VerticallyScrollable) { throw 'Vertical scrolling is unavailable.' }
                $before=$pattern.Current.VerticalScrollPercent
                $amount=if ($request.direction -eq 'down') {[Windows.Automation.ScrollAmount]::LargeIncrement}
                        else {[Windows.Automation.ScrollAmount]::LargeDecrement}
                $issued=$true
                $pattern.Scroll([Windows.Automation.ScrollAmount]::NoAmount,$amount)
                $check={ $after=$pattern.Current.VerticalScrollPercent; if ($request.direction -eq 'down') {$after -gt $before} else {$after -lt $before} }
            }
            'navigate' {
                Activate-Window $target
                Confirm-Focus $target
                Write-Text $target $request.text
                if (!(Verify { (Read-Text $target) -ceq $request.text })) { throw 'Address bar contents could not be verified.' }
                Keyboard $target '' $true
            }
            default { throw 'Unknown UI Automation operation.' }
        }
        $change=$clock.Elapsed.TotalMilliseconds
        $stage='verification'
        $status=if ($request.operation -eq 'navigate') { Confirm-Page $target }
                elseif ($null -ne $check -and (Verify $check)) {'verified'} else {'unverified'}
        $result=@{status=$status;issued=$issued;fallback=$fallback
            lookup_ms=$lookup;mutation_ms=($change-$lookup);verification_ms=($clock.Elapsed.TotalMilliseconds-$change)}
    }
} catch {
    $result=@{status=if ($issued) {'unverified'} else {'failed'};message=$_.Exception.Message;stage=$stage;issued=$issued;fallback=$fallback}
}
if ($request.operation -eq 'navigate') { $result.submission_attempted=$submissionAttempted }
[Console]::WriteLine(($result | ConvertTo-Json -Depth 8 -Compress))


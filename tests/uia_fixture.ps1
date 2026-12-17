$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationFramework
[xml]$xaml=@"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Nexus UIA Fixture" Width="490" Height="380" Topmost="True">
 <StackPanel Margin="24">
  <TextBox x:Name="Editor" AutomationProperties.AutomationId="fixture-editor" AutomationProperties.Name="Fixture editor" />
  <TextBox x:Name="FocusEditor" AutomationProperties.AutomationId="fixture-focus-editor" />
  <PasswordBox AutomationProperties.Name="Fixture password" />
  <WrapPanel>
   <Button x:Name="ApplyButton" AutomationProperties.AutomationId="fixture-apply">Apply</Button>
   <Button IsEnabled="False" AutomationProperties.AutomationId="fixture-disabled">Disabled</Button>
   <Button>Duplicate</Button><Button>Duplicate</Button>
  </WrapPanel>
  <TextBlock x:Name="StatusText">Pending</TextBlock>
  <ComboBox AutomationProperties.AutomationId="fixture-options" SelectedIndex="0">
   <ComboBoxItem>Alpha</ComboBoxItem><ComboBoxItem>Beta</ComboBoxItem>
  </ComboBox>
  <ScrollViewer Height="100" VerticalScrollBarVisibility="Visible" AutomationProperties.AutomationId="fixture-scroll">
   <StackPanel><TextBlock Height="250">Top</TextBlock><TextBlock Height="250">Bottom</TextBlock></StackPanel>
  </ScrollViewer>
 </StackPanel>
</Window>
"@
$window=[Windows.Markup.XamlReader]::Load([Xml.XmlNodeReader]::new($xaml))
$button=$window.FindName('ApplyButton')
$status=$window.FindName('StatusText')
$count=@{value=0}
$button.Add_Click({$count.value++;$status.Text="Applied $($count.value)"})
$window.FindName('FocusEditor').Add_TextChanged({$null=$button.Focus()})
$window.Add_ContentRendered({
    $null=$window.Activate()
    $handle=[Windows.Interop.WindowInteropHelper]::new($window).Handle.ToInt64()
    [Console]::WriteLine($handle)
})
$null=$window.ShowDialog()


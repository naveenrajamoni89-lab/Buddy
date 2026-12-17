"""A lazy Playwright session with a dedicated Windows Chrome profile."""
import asyncio
import importlib.util
import os
import re
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlsplit
import uuid

from .commands import BrowserCommand, browser_url

MAX_TABS = 12
SCREEN_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TEXT_LIMIT = 2200


class BrowserError(Exception):
    """A user-facing browser operation failure."""


class BrowserSession:
    def __init__(self, data_dir: Path):
        self.profile = (data_dir / "browser-profile").resolve()
        self.screenshots = data_dir / "screenshots"
        self.manager = None
        self.context = None
        self.active = None
        self.lock = asyncio.Lock()

    async def start(self):
        if self.context is not None:
            return
        if importlib.util.find_spec("playwright") is None:
            raise BrowserError("Install the optional Playwright packages to use browser commands.")
        from playwright.async_api import async_playwright

        channel = os.getenv("NEXUS_BROWSER_CHANNEL", "chrome")
        if channel not in ("chrome", "chromium"):
            raise BrowserError("Choose chrome or chromium for the Nexus browser channel.")
        self.profile.mkdir(parents=True, exist_ok=True)
        self.manager = async_playwright()
        driver = await self.manager.start()
        self.context = await driver.chromium.launch_persistent_context(
            str(self.profile), channel=channel, headless=os.getenv("NEXUS_BROWSER_HEADLESS") == "1",
            timeout=18000, accept_downloads=False, chromium_sandbox=True,
        )
        self.context.set_default_timeout(5000)
        self.context.set_default_navigation_timeout(12000)
        await self.context.add_init_script("""(() => {
            let focused = document.hasFocus() ? Date.now() : 0;
            window.addEventListener('focus', event => {
                if (event.isTrusted && event.target === window) focused = Date.now();
            });
            Object.defineProperty(window, '__nexusFocusTime', {get: () => focused});
        })()""")
        self.context.on("close", self.context_closed)

    def context_closed(self, context):
        if self.context == context:
            self.context = None
            self.active = None

    async def _close(self):
        context, manager = self.context, self.manager
        self.context = self.manager = self.active = None
        try:
            if context is not None:
                await context.close()
        finally:
            if manager is not None:
                await manager.__aexit__(None, None, None)

    async def close(self):
        async with self.lock:
            await self._close()

    async def execute(self, command: BrowserCommand):
        async with self.lock:
            if command.kind == "end":
                await self._close()
                return "The Nexus browser session is closed.", None
            # Validate navigation before starting or changing a browser window.
            if command.kind in ("open", "new"):
                browser_url(command.value)
            if self.context is None and command.kind not in ("open", "new", "search", "play"):
                if command.kind == "tabs":
                    return "There are no Nexus browser tabs.", {"browser_tabs": []}
                raise BrowserError("Open a page in the Nexus browser first.")
            try:
                async with asyncio.timeout(105 if command.kind in ("play", "result") else 42):
                    if self.context is None and self.manager is not None:
                        await self._close()
                    await self.start()
                    return await self.dispatch(command)
            except asyncio.CancelledError:
                # Closing the dedicated context prevents a pending driver action from continuing.
                try:
                    async with asyncio.timeout(5):
                        await self._close()
                except Exception:
                    pass
                raise
            except (BrowserError, ValueError):
                raise
            except TimeoutError as exc:
                try:
                    async with asyncio.timeout(5):
                        await self._close()
                except Exception:
                    pass
                raise BrowserError("The browser operation timed out. Its result could not be verified.") from exc
            except Exception as exc:
                from playwright.async_api import Error, TimeoutError as DriverTimeout

                if not isinstance(exc, Error):
                    raise
                if self.context is None and self.manager is not None:
                    await self._close()
                    raise BrowserError("Could not start the configured Chrome or Chromium browser.") from exc
                if isinstance(exc, DriverTimeout):
                    raise BrowserError("The browser action timed out. Nexus did not repeat it.") from exc
                detail = str(exc)
                if "ERR_CERT_" in detail or "ERR_SSL_" in detail:
                    raise BrowserError("Chrome could not verify the website's TLS connection.") from exc
                if any(code in detail for code in ("ERR_NAME_NOT_RESOLVED", "ERR_INTERNET_DISCONNECTED",
                                                    "ERR_CONNECTION_REFUSED", "ERR_CONNECTION_TIMED_OUT")):
                    raise BrowserError("Chrome could not connect to the website.") from exc
                raise BrowserError("Playwright could not complete the browser operation.") from exc

    def pages(self):
        return [page for page in self.context.pages if not page.is_closed()]

    async def current(self):
        if self.active is None or self.active.is_closed():
            pages = self.pages()
            self.active = pages[-1] if pages else await self.context.new_page()
        return self.active

    async def describe(self, page):
        # Query strings and fragments can contain secrets. Leave them in Chrome.
        parsed = urlsplit(page.url)
        safe_url = parsed._replace(netloc=parsed.netloc.rsplit("@", 1)[-1], query="", fragment="").geturl()
        return {"browser_title": (await page.title())[:180], "browser_url": safe_url}

    async def navigation_result(self, page, response):
        browser_url(page.url)
        if response is None:
            raise BrowserError("The browser did not return a page response.")
        if not response.ok:
            raise BrowserError(f"The website returned HTTP {response.status}.")
        from playwright.async_api import TimeoutError as DriverTimeout
        try:
            await page.wait_for_function("""() => {
                const body = document.body;
                if (!body || !body.checkVisibility({opacityProperty:true, visibilityProperty:true})) return false;
                if (body.innerText.trim()) return true;
                return [...body.querySelectorAll('img,video,canvas,input,button,svg')].some(el =>
                    el.checkVisibility({opacityProperty:true, visibilityProperty:true}) &&
                    el.offsetWidth > 0 && el.offsetHeight > 0 &&
                    (el.tagName !== 'IMG' || el.naturalWidth > 0));
            }""", timeout=18000 if urlsplit(page.url).hostname == "www.youtube.com" else 6500)
        except DriverTimeout as exc:
            raise BrowserError("No visible page content loaded. Check the address or connection.") from exc
        data = await self.describe(page)
        return "The page loaded in the Nexus browser.", data

    async def navigate(self, page, url):
        await page.bring_to_front()
        try:
            return await self.navigation_result(page, await page.goto(browser_url(url), wait_until="domcontentloaded"))
        except Exception:
            if not page.is_closed() and (page.url == "about:blank" or await page.evaluate("!document.body?.innerText.trim() && !document.querySelector('img, video, input, canvas')")):
                if len(self.pages()) == 1:
                    await self._close()
                else:
                    await page.close()
            raise

    async def play_youtube(self, page, query, position=0):
        from playwright.async_api import TimeoutError as DriverTimeout

        if not position:
            await self.navigate(page, "https://www.youtube.com/results?" + urlencode({"search_query": query}))
        if urlsplit(page.url).hostname != "www.youtube.com":
            raise BrowserError("YouTube redirected the search. Check the browser before trying again.")
        links = page.locator('ytd-video-renderer:visible a#video-title[href^="/watch?"]:visible')
        try:
            await links.first.wait_for(state="visible", timeout=8000)
        except DriverTimeout as exc:
            raise BrowserError("No YouTube videos appeared. Check for a consent or sign-in prompt.") from exc
        terms = set(re.findall(r"\w+", query.casefold())) - {"the", "song", "by", "a", "music", "video"}
        if len(terms) >= 3 and query.casefold().endswith(" sound"):
            terms.discard("sound")
        for index, link in enumerate((await links.all())[:10], 1):
            title = (await link.inner_text()).strip()
            if index == position or (not position and terms and terms <= set(re.findall(r"\w+", title.casefold()))):
                break
        else:
            raise BrowserError("I couldn't verify that video. Try “play the first result” or give its title.")
        from urllib.parse import parse_qs
        video_id = parse_qs(urlsplit(await link.get_attribute("href")).query).get("v", [""])[0]
        if not re.fullmatch(r"[\w-]{11}", video_id):
            raise BrowserError("The selected video link could not be verified.")
        await link.click()
        try:
            skip = page.locator("#movie_player.ad-showing button.ytp-skip-ad-button:visible, "
                                "#movie_player.ad-showing button.ytp-ad-skip-button-modern:visible").first
            playing = """id => {
                const player = document.querySelector('#movie_player');
                const video = player?.querySelector('video');
                return location.hostname === 'www.youtube.com' &&
                    new URL(location.href).searchParams.get('v') === id &&
                    !player?.classList.contains('ad-showing') && video && !video.paused &&
                    !video.muted && video.volume > 0 && video.currentTime > 0.5 && video.readyState >= 3;
            }"""
            for attempt in range(30):
                try:
                    await page.wait_for_function(playing, arg=video_id, timeout=1800)
                    break
                except DriverTimeout:
                    if attempt == 29:
                        raise
                    if await skip.is_visible():
                        await skip.click(timeout=1500)
        except DriverTimeout as exc:
            raise BrowserError("Playback couldn't be confirmed. Check the YouTube player for ads, mute or sign-in prompts.") from exc
        return f"Playing {title} on YouTube.", await self.describe(page)

    async def dispatch(self, command):
        if command.kind == "tabs":
            tabs = [{"number": index, **await self.describe(page), "active": page == self.active}
                    for index, page in enumerate(self.pages(), start=1)]
            return f"Found {len(tabs)} Nexus browser tabs.", {"browser_tabs": tabs}
        if command.kind == "switch":
            pages = self.pages()
            if command.tab < 1 or command.tab > len(pages):
                raise BrowserError("That tab number is unavailable.")
            self.active = pages[command.tab - 1]
            await self.active.bring_to_front()
            if self.active.is_closed():
                raise BrowserError("The selected tab closed.")
            return f"Selected tab {command.tab}.", await self.describe(self.active)
        if command.kind == "new":
            if len(self.pages()) >= MAX_TABS:
                raise BrowserError("Close a Nexus tab before opening another.")
            if self.active is None and len(self.pages()) == 1 and self.pages()[0].url == "about:blank":
                self.active = self.pages()[0]
            else:
                self.active = await self.context.new_page()
            return await self.navigate(self.active, command.value)
        if command.kind in ("result", "click", "scroll", "close", "back") and os.getenv("NEXUS_BROWSER_HEADLESS") != "1":
            candidates = []
            for tab in self.pages():
                focused, timestamp = await tab.evaluate("[document.hasFocus(), window.__nexusFocusTime || 0]")
                candidates.append(((focused, timestamp), tab))
            candidates.sort(key=lambda item: item[0], reverse=True)
            if not candidates or (len(candidates) > 1 and candidates[0][0] == candidates[1][0]):
                raise BrowserError("Bring one Nexus browser tab into view so I can identify it.")
            self.active = candidates[0][1]
        page = await self.current()
        if command.kind == "result":
            parsed = urlsplit(page.url)
            if parsed.hostname != "www.youtube.com" or parsed.path != "/results":
                raise BrowserError("Open YouTube search results first, then choose a video by number.")
            return await self.play_youtube(page, "", command.tab)
        if command.kind == "scroll":
            before = await page.evaluate("window.scrollY")
            await page.evaluate("n => window.scrollBy(0, n * innerHeight * 0.8)", 1 if command.value == "down" else -1)
            await page.wait_for_function("before => window.scrollY !== before", arg=before, timeout=1500)
            return "The page scrolled.", await self.describe(page)
        if command.kind == "click":
            label = re.compile("^" + re.escape(command.value) + "$", re.I)
            control = page.get_by_role("button", name=label).or_(page.get_by_role("link", name=label))
            if await control.count() != 1 or not await control.is_visible():
                raise BrowserError("Please give the exact label of one visible button or link.")
            if await control.get_attribute("download") is not None:
                raise BrowserError("Download controls require manual selection.")
            before = page.url
            state = await control.evaluate("el => [el.ariaPressed, el.ariaExpanded, el.innerText]")
            await control.click()
            if page.url == before and await control.is_visible() and state == await control.evaluate(
                    "el => [el.ariaPressed, el.ariaExpanded, el.innerText]"):
                raise BrowserError("I clicked once but couldn't verify a change. Check the page.")
            return f"Clicked {command.value}.", await self.describe(page)
        if command.kind == "play":
            return await self.play_youtube(page, command.value)
        if command.kind == "close":
            last_tab = len(self.pages()) == 1
            async with page.expect_event("close", timeout=5000):
                await page.close(run_before_unload=True)
            if not page.is_closed():
                raise BrowserError("The tab did not close.")
            self.active = None
            if last_tab and self.context is not None and not self.pages():
                await self._close()
            return "The active tab closed.", None
        if command.kind == "open":
            return await self.navigate(page, command.value)
        if command.kind == "search":
            return await self.navigate(page, "https://www.google.com/search?" + urlencode({"q": command.value}))
        browser_url(page.url)
        if command.kind == "back":
            previous = page.url
            response = await page.go_back(wait_until="domcontentloaded")
            if response is None and page.url != previous:
                if page.url != "about:blank":
                    browser_url(page.url)
                return "Went back in the active tab.", await self.describe(page)
            return await self.navigation_result(page, response)
        if command.kind in ("read", "summarize"):
            text = await page.evaluate(
                """limit => {
                    const main = Array.from(document.querySelectorAll('main')).find(
                        element => element.getClientRects().length && getComputedStyle(element).visibility === 'visible');
                    return (main?.innerText || document.body?.innerText || '').trim().slice(0, limit + 1);
                }""", TEXT_LIMIT,
            )
            if not text:
                raise BrowserError("There is no readable text on this page.")
            return "Read the visible page text.", {
                **await self.describe(page), "browser_text": text[:TEXT_LIMIT], "browser_truncated": len(text) > TEXT_LIMIT,
            }
        if command.kind == "links":
            links = await page.evaluate(
                """() => Array.from(document.querySelectorAll('a[href]:not([download])'))
                .filter(link => link.getClientRects().length && getComputedStyle(link).visibility === 'visible')
                .map(link => (link.getAttribute('aria-label') || link.innerText).trim())
                .filter(Boolean).slice(0, 15).map(label => label.slice(0, 120))"""
            )
            return f"Found {len(links)} visible link labels.", {**await self.describe(page), "browser_links": links}
        if command.kind == "follow":
            link = page.get_by_role("link", name=command.value, exact=True)
            if await link.count() != 1 or not await link.is_visible() or await link.get_attribute("download") is not None:
                raise BrowserError("The visible link label must match exactly one navigable link.")
            target = await link.evaluate("link => link.href")
            return await self.navigate(page, target)
        if command.kind in ("fill_search", "submit_search"):
            return await self.search_form(page, command)
        if command.kind == "screenshot":
            png = await page.screenshot(type="png", timeout=8000)
            if not png.startswith(SCREEN_SIGNATURE):
                raise BrowserError("The browser screenshot could not be verified.")
            self.screenshots.mkdir(parents=True, exist_ok=True)
            path = self.screenshots / f"browser-{uuid.uuid4().hex}.png"
            pending = path.with_suffix(".tmp")
            try:
                pending.write_bytes(png)
                pending.replace(path)
            finally:
                pending.unlink(missing_ok=True)
            return "Browser screenshot saved.", {"path": str(path), "bytes": len(png)}
        raise BrowserError("Unsupported browser action.")

    async def search_form(self, page, command):
        field = page.locator("input[type=search][name]")
        if await field.count() != 1 or not await field.is_visible() or not await field.is_editable():
            raise BrowserError("The page needs exactly one visible, editable search field.")
        form = await field.evaluate(
            """input => input.form && {
                method: input.form.method, action: input.form.action, name: input.name, value: input.value,
                single: Array.from(input.form.elements).filter(item => item.name && !item.disabled).length === 1
            }"""
        )
        if not form or form["method"] != "get" or not form["single"]:
            raise BrowserError("This command requires a GET form with one named search field.")
        action = urlsplit(browser_url(form["action"]))
        current = urlsplit(page.url)
        action_port = action.port or (443 if action.scheme == "https" else 80)
        current_port = current.port or (443 if current.scheme == "https" else 80)
        if (action.scheme, action.hostname, action_port) != (current.scheme, current.hostname, current_port):
            raise BrowserError("The search form must submit to the current website.")
        if command.kind == "fill_search":
            await field.fill(command.value)
            if await field.input_value() != command.value:
                raise BrowserError("The search field contents could not be verified.")
            return "The browser search field was filled.", None
        if not form["value"].strip():
            raise BrowserError("Fill the browser search field before submitting it.")
        query = urlencode({form["name"]: form["value"]})
        return await self.navigate(page, action._replace(query=query, fragment="").geturl())


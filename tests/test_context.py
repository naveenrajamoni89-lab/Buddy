import asyncio
from unittest.mock import AsyncMock, Mock

from backend.core.orchestrator import Orchestrator
from backend.windows import context
from backend.commands.screen import screen_intent


def test_followups_and_tone():
    model = Mock()
    for phrase, expected in [
        ("Play that first song.", ("result", 1)),
        ("Could you put on the second track please?", ("result", 2)),
        ("Please click on the History link.", ("click", "history")),
        ("Would you mind closing this tab for me?", ("close", "")),
        ("Get rid of the active tab", ("close", "")),
        ("Don't close this tab.", None),
        ("Remember to close this tab.", None),
    ]:
        assert asyncio.run(screen_intent(phrase, model)) == expected


def test_named_click_requires_one_match(tmp_path, monkeypatch):
    app = Orchestrator(tmp_path)
    app.desktop.enabled = True
    app.desktop.current = (22, 44)
    monkeypatch.setattr(context, "foreground", lambda: (22, 44))
    monkeypatch.setattr(context, "process_info", lambda pid: {"exe": "fixture.exe"})
    app.controller.identify_window = Mock(return_value=object())
    button = {"role": "Button", "enabled": True, "name": "Next"}
    app.controller.read_tree = AsyncMock(return_value={"nodes": [button]})
    app.controller.interact = AsyncMock(return_value={"status": "verified"})
    assert asyncio.run(app.execute("Hit the Next button"))["status"] == "completed"
    assert app.controller.interact.await_args.args[1].selector.name == "Next"
    app.controller.read_tree.return_value = {"nodes": [button, button]}
    assert asyncio.run(app.execute("Click Next"))["status"] == "failed"
    app.controller.interact.assert_awaited_once()


def test_context_commands(tmp_path, monkeypatch):
    app = Orchestrator(tmp_path)
    monkeypatch.setattr(context, "foreground", lambda: (22, 44))
    monkeypatch.setattr(context, "process_info", lambda pid: {"exe": "notepad.exe"})
    app.controller.identify_window = Mock(return_value=object())
    app.controller.read_tree = AsyncMock(return_value={"nodes": [
        {"role": "Button", "enabled": True, "name": "Next"},
        {"role": "Button", "enabled": True, "name": "Private", "protected": True},
    ]})
    app.controller.interact = AsyncMock(return_value={"status": "verified"})

    async def run():
        assert (await app.execute("List buttons"))["status"] == "failed"
        await app.execute("Enable screen context")
        result = await app.execute("Do this task.")
        assert "Next" in result["message"] and "Private" not in result["message"]
        app.controller.interact.assert_not_called()
        assert (await app.execute("Type Hello here"))["status"] == "completed"
        assert app.controller.interact.await_args.args[1].blank_only
        monkeypatch.setattr(context, "foreground", lambda: (33, 77))
        assert (await app.execute("Type Hello here"))["status"] == "failed"
        app.controller.interact.assert_awaited_once()
        await app.execute("Disable screen context")
        assert app.desktop.current is None

    asyncio.run(run())


def test_chord_edges(tmp_path, monkeypatch, capsys):
    app = Orchestrator(tmp_path)
    states = iter([False, True, True, False])
    def pressed():
        state = next(states, None)
        if state is None:
            raise asyncio.CancelledError()
        return state
    monkeypatch.setattr(context, "talk_pressed", pressed)

    async def run():
        try:
            await app.desktop.monitor()
        except asyncio.CancelledError:
            pass

    asyncio.run(run())
    assert capsys.readouterr().out.splitlines() == ['{"talk": true}', '{"talk": false}']

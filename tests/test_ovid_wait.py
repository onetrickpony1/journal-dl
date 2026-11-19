# journal-dl: download journal article PDFs with your own library sign-in.
# Copyright (C) 2026 journal-dl contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License,
# or (at your option) any later version. It is distributed WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the LICENSE file and LEGAL.md.

"""Issue #17: "Opening Ovid through the library" waited forever after Ovid had opened in a new tab.
Playwright's sync API only takes in a new tab while one of its calls runs, and the wait loop only slept."""
import socket
import subprocess
import urllib.request

import pytest
from playwright.sync_api import sync_playwright

from journal_dl import browser, ovid, settings, sites


class Page:
    def __init__(self, ctx, url="about:blank"):
        self.ctx, self.url, self.closed = ctx, url, False

    def is_closed(self):
        return self.closed

    def close(self):
        self.closed = True
        self.ctx.pages.remove(self)

    def wait_for_timeout(self, ms):
        self.ctx.events()                  # like Playwright: events are taken in while a call runs

    def goto(self, url, **kw):
        self.url = url


class Ctx:
    """Ovid opens in a new tab, which only shows in .pages once a Playwright call has run."""
    def __init__(self):
        self.pages, self.pending = [], []

    def new_page(self):
        pg = Page(self)
        self.pages.append(pg)
        return pg

    def events(self):
        self.pages += self.pending
        self.pending = []

    def cookies(self, *a):
        self.events()
        return []


def test_wait_loop_sees_the_tab_the_library_opened(monkeypatch):
    monkeypatch.setattr(sites.time, "sleep", lambda s: None)
    monkeypatch.setattr(ovid, "wait_ready", lambda tab, ms=1500: None)
    monkeypatch.setattr(settings, "S", {})
    monkeypatch.setattr(sites.signin, "needed", lambda: False)
    monkeypatch.setattr(sites, "SIGNIN_WAIT_S", 2)
    ctx = Ctx()
    ovid_tab = Page(ctx, "https://ovidsp.example/ovid-new-a/ovidweb.cgi?QS2=x")
    ctx.pending.append(ovid_tab)
    assert sites.OvidSite()._through_library(ctx) is ovid_tab


def test_pause_without_open_tabs_still_takes_in_events(monkeypatch):
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    ctx = Ctx()
    ctx.pending.append(Page(ctx))
    browser.pause(ctx, 1)
    assert len(ctx.pages) == 1


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_pause_sees_a_tab_opened_outside_playwright():
    """The real thing: a tab opened in the browser (not by this Playwright client) appears after pause()."""
    with sync_playwright() as p:
        port = _free_port()
        try:
            b = p.chromium.launch(channel="chrome", headless=True, args=[f"--remote-debugging-port={port}"])
        except Exception:
            try:
                b = p.chromium.launch(channel="chromium", headless=True, args=[f"--remote-debugging-port={port}"])
            except Exception:
                pytest.skip("no Chrome or Chromium to test with")
        try:
            ctx = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}").contexts[0]
            ctx.new_page()
            req = urllib.request.Request(f"http://127.0.0.1:{port}/json/new?about:blank%23ovidweb.cgi", method="PUT")
            urllib.request.urlopen(req, timeout=10).read()
            for _ in range(10):
                browser.pause(ctx, 0.3)
                if any("ovidweb.cgi" in t.url for t in ctx.pages):
                    break
            assert any("ovidweb.cgi" in t.url for t in ctx.pages)
        finally:
            b.close()

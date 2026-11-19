# journal-dl: download journal article PDFs with your own library sign-in.
# Copyright (C) 2026 journal-dl contributors
# SPDX-License-Identifier: GPL-3.0-or-later
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License,
# or (at your option) any later version. It is distributed WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the LICENSE file and LEGAL.md.

"""Issue #18: after clicking an issue (or a results page), the check ran on the page we came from when
Ovid took more than a moment to answer."""
import pytest

from journal_dl import ovid

OLD = "Journal of Applied Psychology\nVolume 111(12) pgs. 1716-1859 December 2026\n"
NEW = "Journal of Applied Psychology\nVolume 110(12) pgs. 1561-1704 December 2025\n"
ISSUE = {"year": "2025", "volume": "110", "issue": "12", "link_text": "Volume 110 (12)",
         "link_title": "Vol 110 December 2025", "date_text": "December 2025"}


class Loc:
    def __init__(self, page, sel):
        self.page, self.sel = page, sel

    def count(self):
        if "Current Page" in self.sel or "Next Page" in self.sel:
            return 1
        if "a.tlink" in self.sel:
            return 1
        if "li.expandable" in self.sel:
            return 1
        return 0

    @property
    def first(self):
        return self

    def nth(self, i):
        return self

    def get_attribute(self, name):
        if "Current Page" in self.sel:
            return f"Current Page {self.page.results_page}"
        if name == "title":
            return ISSUE["link_title"]
        if name == "aria-expanded":
            return "true"
        return None

    def click(self, **kw):
        self.page.clicked(self.sel)


class Page:
    """Ovid with a slow answer: after a click, the old page stays for `slow` short waits."""
    url = "https://ovidsp.example/ovid-new-a/ovidweb.cgi?QS2=x"

    def __init__(self, slow, between_error=False):
        self.slow, self.left, self.text, self.results_page = slow, None, OLD, 1
        self.between_error, self.target = between_error, None

    def locator(self, sel, has_text=None):
        return Loc(self, sel)

    def clicked(self, sel):
        self.left = self.slow
        self.target = "results" if "Page" in sel else "issue"

    def wait_for_timeout(self, ms):
        if self.left is not None:
            self.left -= 1
            if self.left <= 0:
                if self.target == "issue":
                    self.text = NEW
                else:
                    self.results_page += 1
                self.left = None

    def wait_for_load_state(self, state="load"):
        pass

    def inner_text(self, sel):
        if self.between_error and self.left is not None and self.left == 1:
            raise RuntimeError("Execution context was destroyed, most likely because of a navigation")
        return self.text

    def title(self):
        return "Ovid: Table of Contents, Journal of Applied Psychology"


def test_open_issue_waits_for_a_slow_page():
    page = Page(slow=8)                       # well past the old fixed 1.5 s
    ovid.open_issue(page, ISSUE)
    assert ovid.on_issue(page, ISSUE)


def test_open_issue_rides_out_errors_between_pages():
    page = Page(slow=4, between_error=True)
    ovid.open_issue(page, ISSUE)
    assert ovid.on_issue(page, ISSUE)


def test_open_issue_still_fails_when_the_issue_never_comes(monkeypatch):
    monkeypatch.setattr(ovid, "NAV_WAIT_S", 0)
    page = Page(slow=10**6)
    with pytest.raises(ovid.AdapterError, match="opened issue heading"):
        ovid.open_issue(page, ISSUE)


def test_next_results_page_waits_for_a_slow_page():
    page = Page(slow=8)
    assert ovid.next_results_page(page)
    assert ovid.current_results_page(page) == 2

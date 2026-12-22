"""ui.py on the screen: which node a command means, and what a gate may call absent, gone, on or clean.

The trees here are the ones that were read wrong. Most come in pairs: the screen where the harness
answered for another control, and the nearly identical one where it has to keep working.
"""
import html
import os
import subprocess
import sys
import unittest

from harness import Case, PKG, UI

LAUNCHER = "com.google.android.apps.nexuslauncher"


def n(cls, bounds, *children, **attrs):
    """One node: `n("TextView", (0, 0, 100, 50), text="Home")`. A newline in a text survives the XML."""
    base = {"text": "", "resource-id": "", "class": "android." + ("view." if cls in ("View", "ViewGroup") else "widget.") + cls,
            "package": PKG, "content-desc": "", "checkable": "false", "checked": "false", "clickable": "false",
            "enabled": "true", "focused": "false", "scrollable": "false", "password": "false", "selected": "false"}
    base.update({{"desc": "content-desc", "rid": "resource-id"}.get(k, k): v for k, v in attrs.items()})
    body = " ".join('%s="%s"' % (k, html.escape(v).replace("\n", "&#10;")) for k, v in base.items())
    return '<node %s bounds="[%d,%d][%d,%d]">%s</node>' % ((body,) + tuple(bounds) + ("".join(children),))


def text(label, bounds, **attrs):
    return n("TextView", bounds, text=label, **attrs)


def delete(y1, y2):
    return n("ImageButton", (900, y1, 1040, y2), desc="Delete", clickable="true")


def switch(y1, y2, on):
    return n("View", (900, y1, 1040, y2), checkable="true", clickable="true", checked="true" if on else "false")


def screen(*children, **attrs):
    return ("<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">"
            + n("FrameLayout", (0, 0, 1080, 2400), *children, **attrs) + "</hierarchy>")


class Screen(Case):
    def ui(self, xml, *args, **over):
        return self.run_ui(*args, STUB_DUMP=self.with_dump(xml), **over)

    def fresh(self):
        """The same device, before anything was sent to it."""
        for name in ("device_state.json", "adb.log"):
            if os.path.exists(os.path.join(self.dir, name)):
                os.remove(os.path.join(self.dir, name))

    def passes(self, r):
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)

    def refuses(self, r, why):
        self.assertNotEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, why)

    def taps(self):
        return [c[len("shell input tap "):] for c in self.adb_calls() if c.startswith("shell input tap")]

    def swipes(self):
        return [c for c in self.adb_calls() if c.startswith("shell input swipe")]


QUOTED = screen(text('Delete "QA_Item1"', (40, 200, 600, 300)), text('"QA_Q"', (40, 400, 600, 500)),
                text("Total qty=5", (40, 600, 600, 700)),
                n("Button", (40, 800, 600, 900), text="Save", enabled="false", clickable="true"))


class WhatASelectorMeans(Screen):
    def test_a_text_that_ends_with_a_quote_is_not_absent(self):
        # `.strip('"')` took the quote that belongs to the text, so a dialog on screen was "gone".
        r = self.ui(QUOTED, "assert", 'text=Delete "QA_Item1"', "--absent")
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "ASSERT FAILED")
        r = self.ui(QUOTED, "wait", 'text=Delete "QA_Item1"', "--gone", "--timeout", "2")
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)

    def test_a_text_that_is_all_quoted_is_found_with_its_quotes(self):
        self.passes(self.ui(QUOTED, "assert", 'text="QA_Q"'))

    def test_quotes_around_a_value_still_only_delimit_it(self):
        self.passes(self.ui(QUOTED, "assert", 'text="Save" enabled=false'))
        self.passes(self.ui(QUOTED, "assert", "desc= enabled=false"))      # an empty value, then a condition

    def test_a_text_with_an_equals_sign_is_not_absent_because_it_was_cut_in_two(self):
        # Read as text='Total' plus a key `qty` that nothing reached: "absent", with the text on screen.
        r = self.ui(QUOTED, "assert", "text=Total qty=5", "--absent")
        self.refuses(r, "unknown selector key: qty")
        self.assertSaid(r, 'text="')
        self.passes(self.ui(QUOTED, "assert", 'text="Total qty=5"'))
        self.assertEqual(1, self.ui(QUOTED, "assert", 'text="Total qty=5"', "--absent").returncode)

    def test_a_text_copied_from_dump_is_the_text_on_the_screen(self):
        # `dump` prints a line break as \n, so that is what gets pasted: "absent", with the message showing.
        two = screen(text("Session expired\nSign in again", (40, 200, 600, 300)))
        self.assertSaid(self.ui(two, "dump"), r"Session expired\nSign in again")
        for sel in (r"text=Session expired\nSign in again", r'text="Session expired\nSign in again"', r"text~=expired\nSign"):
            self.passes(self.ui(two, "assert", sel))
            self.assertEqual(1, self.ui(two, "assert", sel, "--absent").returncode, sel)
        self.passes(self.ui(screen(text(r"C:\new", (40, 200, 600, 300))), "assert", r"text=C:\new"))

    def test_a_flag_that_is_neither_true_nor_false_is_refused(self):
        self.refuses(self.ui(QUOTED, "assert", "text=Save enabled=no", "--absent"), "enabled takes =true or =false")
        self.passes(self.ui(QUOTED, "assert", "text=Save enabled=true", "--absent"))

    def test_a_mistyped_key_is_refused_whatever_is_on_screen(self):
        # It was only refused when some node happened to match every condition before it.
        self.refuses(self.ui(QUOTED, "assert", "text=Nope enbled=false", "--absent"), "unknown selector key: enbled")


LONG = "Your session expired. Sign in again to upload the 3 notes that are still pending here.\nTODO placeholder"


class WhatDumpPrints(Screen):
    def test_a_long_text_is_printed_whole_and_on_one_line(self):
        # Cut at 70 with a closing quote: it read as the app's own text being cut, and a sweep that greps
        # `dump` for placeholder words never saw what came after.
        xml = screen(text(LONG, (0, 100, 900, 200)), text("", (0, 300, 900, 400), desc="d" * 90))
        r = self.ui(xml, "dump")
        self.passes(r)
        self.assertSaid(r, LONG.replace("\n", "\\n") + '"')
        self.assertSaid(r, "d" * 90)
        self.assertEqual(2, len(r.stdout.splitlines()), "one node, one line")

    def test_watch_prints_a_long_text_whole(self):
        self.assertSaid(self.ui(screen(text(LONG, (0, 100, 900, 200))), "watch", "0.1"), "TODO placeholder")


def row(title, y, deletes=True, rid="", cls="LinearLayout"):
    return n(cls, (0, y, 1080, y + 300), text(title, (40, y + 40, 500, y + 100), rid=rid),
             *([delete(y + 80, y + 220)] if deletes else []))


def rows(deletes2=False, **kw):
    return row("QA_Item1", 200, **kw) + row("QA_Item2", 500, deletes=deletes2, **kw)


FULL = (0, 0, 1080, 2400)
LISTS = {
    "a ScrollView": lambda r: screen(n("ScrollView", FULL, n("LinearLayout", FULL, r), scrollable="true")),
    "a plain container": lambda r: screen(n("LinearLayout", FULL, r)),
    "a ScrollView with a header": lambda r: screen(n("ScrollView", FULL, n(
        "LinearLayout", FULL, text("Header", (0, 0, 400, 100)), n("LinearLayout", (0, 200, 1080, 800), r)), scrollable="true")),
    "a RecyclerView": lambda r: screen(n("RecyclerView", FULL, r, scrollable="true")),
}
IN = ("--in", "text=QA_Item2")


class InsideOneItem(Screen):
    """`--in` answers for the item it names, or not at all."""

    def test_the_neighbours_control_is_never_taken_whatever_the_list_is_made_of(self):
        # Only a RecyclerView was recognised as a list: in the others QA_Item1's Delete was tapped.
        for rid in ("", PKG + ":id/title"):
            for name, build in LISTS.items():
                r = self.ui(build(rows(rid=rid)), "tap", "desc=Delete", *IN)
                self.assertEqual([], self.taps(), f"{name}, id={rid!r}: another item's Delete was tapped")
                self.refuses(r, "is not inside the same item as")

    def test_the_items_own_control_is_still_taken(self):
        for name, build in LISTS.items():
            self.fresh()
            self.passes(self.ui(build(rows(deletes2=True)), "tap", "desc=Delete", *IN))
            self.assertEqual(["970 650"], self.taps(), name)

    def test_a_row_cut_by_the_top_of_the_screen_is_still_another_item(self):
        # Visible bounds: the first row starts at 0, so its title is nearer its top than QA_Item2's is.
        cut = n("LinearLayout", (0, 0, 1080, 260), text("QA_Item1", (40, 0, 500, 60)), delete(40, 180))
        r = self.ui(LISTS["a plain container"](cut + row("QA_Item2", 260, deletes=False)), "tap", "desc=Delete", *IN)
        self.refuses(r, "is not inside the same item as")
        self.assertNoInput()

    def test_the_item_beside_it_is_another_item_too(self):
        # Two columns, or a carousel: no two titles share a left edge, so the neighbour's Delete was tapped.
        def cell(title, x, y=200, x2=None, rid="", deletes=True):
            return n("LinearLayout", (max(x, 0), y, x2 or x + 520, y + 300),
                     text(title, (max(x + 20, 0), y + 20, x + 300, y + 80), rid=rid),
                     *([n("ImageButton", (x + 400, y + 180, x + 500, y + 280), desc="Delete", clickable="true")] if deletes else []))
        titled = {"rid": PKG + ":id/title"}
        for name, first, second in (
                ("two columns", cell("QA_Item1", 0), cell("QA_Item2", 540, deletes=False)),
                ("two columns, with ids", cell("QA_Item1", 0, **titled), cell("QA_Item2", 540, deletes=False, **titled)),
                ("a first card cut by the left edge", cell("QA_Item1", -100, x2=420, **titled),
                 cell("QA_Item2", 440, deletes=False, **titled))):
            r = self.ui(screen(n("HorizontalScrollView", FULL, n("LinearLayout", FULL, first, second), scrollable="true")),
                        "tap", "desc=Delete", *IN)
            self.assertEqual([], self.taps(), name + ": another item's Delete was tapped")
            self.refuses(r, "is not inside the same item as")

    def test_a_row_whose_button_sits_with_its_date_is_one_item(self):
        # Title and subtitle on the left, date and button on the right: two columns of ONE item.
        row = n("ViewGroup", (0, 200, 1080, 400),
                n("ViewGroup", (40, 220, 700, 360), text("QA_Item2", (40, 220, 340, 280)), text("3 notes", (40, 290, 340, 350))),
                n("ViewGroup", (760, 220, 1040, 380), text("12:30", (760, 220, 900, 280)), delete(300, 380)))
        self.passes(self.ui(screen(row), "tap", "desc=Delete", *IN))
        self.assertEqual(["970 340"], self.taps())

    def test_a_control_of_the_list_itself_is_not_the_items(self):
        # QA_Item1 has no Delete either: the one there is belongs to the header, beside the items.
        header = n("LinearLayout", (0, 0, 1080, 200), text("Header", (40, 20, 500, 180)), delete(20, 180))
        items = rows(rid=PKG + ":id/title").replace("Delete", "Other")
        r = self.ui(LISTS["a plain container"](header + items), "tap", "desc=Delete", *IN)
        self.refuses(r, "is not inside the same item as")
        self.assertNoInput()

    def test_a_screen_about_one_record_is_not_a_list(self):
        xml = screen(n("ScrollView", FULL, n("LinearLayout", FULL, text("QA_Item2", (0, 0, 400, 100)), delete(0, 140)),
                       scrollable="true"))
        self.passes(self.ui(xml, "tap", "desc=Delete", *IN))
        self.assertEqual(["970 70"], self.taps())
        self.assertEqual(1, self.ui(xml, "assert", "desc=Delete", *IN, "--absent").returncode)

    def test_a_card_with_its_title_and_its_buttons_in_two_rows_is_one_item(self):
        xml = screen(n("LinearLayout", (0, 200, 1080, 600),
                       n("LinearLayout", (0, 200, 1080, 300), text("QA_Item2", (40, 220, 500, 280))),
                       n("LinearLayout", (0, 300, 1080, 440), text("3 notes", (40, 330, 500, 390)), delete(300, 440))))
        self.passes(self.ui(xml, "tap", "desc=Delete", *IN))
        self.assertEqual(["970 370"], self.taps())

    def test_a_control_only_other_items_have_is_absent_from_this_one(self):
        # The refusal to tap it failed the assert too, so the answer depended on the OTHER rows.
        for name, build in LISTS.items():
            for rid in (PKG + ":id/title",) + (("",) if name == "a RecyclerView" else ()):
                r = self.ui(build(rows(rid=rid)), "assert", "desc=Delete", *IN, "--absent")
                self.assertEqual(0, r.returncode, name + "\n" + r.stdout + r.stderr)
                r = self.ui(build(rows(deletes2=True, rid=rid)), "assert", "desc=Delete", *IN, "--absent")
                self.assertEqual(1, r.returncode, name + ": it has one\n" + r.stdout + r.stderr)

    def test_two_rows_that_only_look_alike_cannot_prove_a_control_absent(self):
        # One card in two rows is the same tree as two items when nothing scrolls and nothing has an id: the
        # Delete on screen may be QA_Item2's own.
        card = (n("LinearLayout", (0, 200, 1080, 300), text("QA_Item2", (40, 220, 500, 280)))
                + n("LinearLayout", (0, 300, 1080, 440), text("3 notes", (40, 320, 500, 380)), delete(300, 440)))
        for name in ("a plain container", "a ScrollView"):
            r = self.ui(LISTS[name](card), "assert", "desc=Delete", *IN, "--absent")
            self.assertNotIn("ok:", r.stdout, name)
            self.refuses(r, "is not inside the same item as")
            self.assertSaid(r, "If they are one card")       # and then --in cannot help: say what can

    def test_a_flat_list_cannot_prove_a_control_absent(self):
        # No node holds the item, so nothing says whose Delete it is — and here QA_Item2 HAS one.
        flat = text("QA_Item1", (40, 240, 500, 300)) + delete(200, 340) + text("QA_Item2", (40, 540, 500, 600)) + delete(500, 640)

        def half(title, y, buttons):
            return (n("View", (0, y, 880, y + 140), text(title, (40, y + 40, 500, y + 100)), clickable="true") + delete(*buttons))
        beside = half("QA_Item1", 200, (200, 340)) + half("QA_Item2", 500, (500, 640))
        below = half("QA_Item1", 200, (340, 480)) + half("QA_Item2", 500, (640, 780))
        for name, items in (("flat", flat), ("title and button", beside), ("title over button", below)):
            r = self.ui(screen(n("View", FULL, items, scrollable="true")), "assert", "desc=Delete", *IN, "--absent")
            self.refuses(r, "is not inside the same item as")
            self.assertNotIn("ok:", r.stdout, name)


def card(y1, y2, *inner, **attrs):
    return n("View", (40, y1, 1040, y2), *inner, clickable="true", **attrs)


def middle_delete(y1, y2):
    return n("Button", (380, y1, 700, y2), desc="Delete", clickable="true")


def items(first_y, *numbers):
    """A list of 300 px rows, each with its own Delete, starting at `first_y`."""
    return screen(n("RecyclerView", FULL, *[row(f"QA_Item{i}", first_y + 300 * k) for k, i in enumerate(numbers)],
                    scrollable="true"))


KEYBOARD = "isVisible=true\n  touchable region=SkRegion((0,1500,1080,2300)(0,2300,1080,2400))"
PILL = "isVisible=true\n  touchable region=SkRegion((900,1000,1080,1400))"


class WhereATapLands(Screen):
    def scrolled(self, before, after, *args):
        return self.ui(before, "tap", *args, STUB_DUMP_AFTER_SWIPE=self.with_dump(after, "after.xml"))

    def test_an_index_is_not_carried_over_a_scroll(self):
        # Clearing the gesture bar scrolled two rows away, and index 7 was then another item's Delete — on the
        # very same bounds, since the rows are of one height.
        r = self.scrolled(items(20, *range(1, 9)), items(20, *range(3, 11)), "desc=Delete", "--index", "7")
        self.assertEqual([], self.taps(), "index 7 is another item now")
        self.refuses(r, "moved")

    def test_a_row_that_came_in_above_is_not_the_one_that_was_named(self):
        # One Delete on screen, under the status bar; the swipe down brings QA_Item2 in above it.
        one = screen(n("RecyclerView", FULL, n("LinearLayout", (0, 0, 1080, 150), delete(10, 150)), scrollable="true"))
        r = self.scrolled(one, items(200, 2, 3), "desc=Delete")
        self.assertEqual([], self.taps(), "the first Delete is QA_Item2's now")
        self.refuses(r, "moved")
        self.fresh()
        self.passes(self.scrolled(one, items(200, 2, 3), "desc=Delete", "--any"))

    def test_the_only_match_under_the_gesture_bar_is_still_tapped_after_the_scroll(self):
        # Rows come in BELOW it, so the first match is the same one.
        bottom = screen(n("RecyclerView", FULL, n("LinearLayout", (0, 2200, 1080, 2400), delete(2260, 2400)), scrollable="true"))
        r = self.scrolled(bottom, items(1600, 8, 9), "desc=Delete")
        self.passes(r)
        self.assertEqual(["970 1750"], self.taps())

    def test_an_item_named_with_in_is_still_found_after_the_scroll(self):
        r = self.scrolled(items(200, *range(1, 9)), items(-100, *range(2, 10)), "desc=Delete", "--in", "text=QA_Item8")
        self.passes(r)
        self.assertEqual(["970 1850"], self.taps())

    def test_an_index_inside_an_item_is_not_the_screens(self):
        # Two buttons of one card, the item named: rows that left above it do not change which is the second.
        def cards(first_y, *numbers):
            return screen(n("RecyclerView", FULL, *[
                n("LinearLayout", (0, y, 1080, y + 300), text(f"QA_Item{i}", (40, y + 40, 500, y + 100)),
                  n("ImageButton", (700, y + 80, 840, y + 220), desc="More", clickable="true"),
                  n("ImageButton", (900, y + 80, 1040, y + 220), desc="More", clickable="true"))
                for y, i in ((first_y + 300 * k, i) for k, i in enumerate(numbers))], scrollable="true"))
        self.passes(self.scrolled(cards(200, *range(1, 9)), cards(-100, *range(2, 10)),
                                  "desc=More", "--in", "text=QA_Item8", "--index", "1"))
        self.assertEqual(["970 1850"], self.taps())

    def test_an_index_on_a_bar_that_does_not_scroll_is_still_tapped(self):
        bar = screen(text("Home", (0, 100, 300, 200), clickable="true"), text("Home", (0, 2290, 300, 2390), clickable="true"))
        self.passes(self.ui(bar, "tap", "text=Home", "--index", "1"))
        self.assertEqual(["150 2340"], self.taps())

    def test_a_control_of_a_bar_is_itself_whatever_the_list_above_it_does(self):
        # The swipe that clears the gesture bar moves the list and not the bar. Its index was refused for that,
        # and a row that came in with the tab's own name was tapped in its place.
        def tabs(*rows):
            return screen(n("RecyclerView", (0, 300, 1080, 2200), *[row(t, 300 + 300 * k) for k, t in enumerate(rows)], scrollable="true"),
                          n("View", (0, 2240, 360, 2400), text("Home", (100, 2260, 260, 2390)), clickable="true"))
        for before, after, index in ((("Home", "QA_Item1"), ("Home", "QA_Item2"), ("--index", "1")),
                                     (("Home", "QA_Item1"), ("QA_Item1", "QA_Item2"), ("--index", "1")),
                                     (("QA_Item1",), ("QA_Item1", "Home"), ())):
            self.fresh()
            self.passes(self.scrolled(tabs(*before), tabs(*after), "text=Home", *index))
            self.assertEqual(["180 2320"], self.taps(), f"{before} → {after}")

    def test_a_list_that_does_not_say_it_scrolls_is_not_a_bar(self):
        # A web page scrolls inside a div, and no node says so. Another item's Delete is then on the same bounds.
        def silent(*numbers):
            return items(20, *numbers).replace('scrollable="true"', 'scrollable="false"')
        r = self.scrolled(silent(*range(1, 9)), silent(*range(3, 11)), "desc=Delete", "--index", "7")
        self.assertEqual([], self.taps(), "index 7 is another item now")
        self.refuses(r, "moved")

    def test_an_index_that_counted_nothing_is_no_index(self):
        # `--index 0` on the only Save of a form.
        def form(y):
            return screen(n("ScrollView", FULL, n("Button", (40, y, 1040, y + 120), text="Save", clickable="true"), scrollable="true"))
        self.passes(self.scrolled(form(2270), form(1670), "text=Save", "--index", "0"))
        self.assertEqual(["540 1730"], self.taps())

    def test_a_title_is_not_a_way_to_press_the_button_in_the_middle_of_its_card(self):
        # The card's centre is the inner button: "tap: QA_Item1", and Delete was pressed.
        xml = screen(card(200, 800, text("QA_Item1", (80, 320, 560, 380)), middle_delete(440, 560)))
        self.passes(self.ui(xml, "tap", "text=QA_Item1"))
        self.assertEqual(["320 350"], self.taps(), "the title, which is what was named")

    def test_nor_after_a_scroll(self):
        def at(y):
            return screen(card(y, y + 300, text("QA_Item1", (80, y + 20, 560, y + 80)), middle_delete(y + 90, y + 210)))
        self.passes(self.scrolled(at(2150), at(1550), "text=QA_Item1"))
        self.assertEqual(["320 1600"], self.taps())

    def test_a_card_that_carries_its_own_label_is_tapped_where_it_has_no_button(self):
        xml = screen(card(200, 800, middle_delete(440, 560), desc="QA_Item1"))
        self.passes(self.ui(xml, "tap", "desc=QA_Item1"))
        x, y = map(int, self.taps()[0].split())
        self.assertTrue(40 <= x < 1040 and 200 <= y < 800, "inside the card")
        self.assertFalse(380 <= x < 700 and 440 <= y < 560, "and not on its Delete")

    def test_a_card_its_buttons_cover_whole_is_refused(self):
        xml = screen(card(200, 800, n("Button", (40, 200, 1040, 800), desc="Play", clickable="true"), desc="QA_Item1"))
        self.refuses(self.ui(xml, "tap", "desc=QA_Item1"), "Play")
        self.assertNoInput()

    def test_a_node_with_no_size_is_not_tapped_and_nothing_is_scrolled_for_it(self):
        # Unproven on a device: a WebView may list what is below the fold with empty bounds.
        for bounds in ((42, 2400, 1038, 2400), (0, 0, 0, 0)):
            xml = screen(n("WebView", FULL, n("CheckBox", bounds, text="Accept terms", clickable="true"), scrollable="true"))
            r = self.ui(xml, "tap", "text=Accept terms")
            self.assertNoInput(f"{bounds} is nowhere on the screen")
            self.refuses(r, "no size")

    def test_scroll_to_keeps_going_past_a_node_with_no_size(self):
        def web(bounds):
            return screen(n("WebView", FULL, n("CheckBox", bounds, text="Accept terms"), scrollable="true"))
        r = self.ui(web((42, 2400, 1038, 2400)), "scroll-to", "text=Accept terms",
                    STUB_DUMP_AFTER_SWIPE=self.with_dump(web((42, 1900, 1038, 2000)), "after.xml"))
        self.passes(r)
        self.assertSaid(r, "found after 1 swipes")


class UnderTheKeyboard(Screen):
    """The tree lists what the keyboard covers, and a gesture that starts on the keys types."""
    LIST = screen(n("ScrollView", (0, 100, 1080, 2400), text("a", (0, 200, 900, 300)), scrollable="true"))

    def test_scroll_to_swipes_above_the_keyboard(self):
        self.ui(self.LIST, "scroll-to", "text=Zed", "--max", "1", STUB_IME=KEYBOARD)
        starts = [int(c.split()[4]) for c in self.swipes()]
        self.assertTrue(starts and all(y < 1500 for y in starts), f"the keys start at y=1500: {self.swipes()}")

    def test_a_stylus_pill_does_not_shorten_the_swipe(self):
        self.ui(self.LIST, "scroll-to", "text=Zed", "--max", "0", STUB_IME=PILL)
        with_pill = self.swipes()
        self.fresh()
        self.ui(self.LIST, "scroll-to", "text=Zed", "--max", "0")
        self.assertEqual(self.swipes(), with_pill)

    def test_a_button_behind_the_keyboard_is_refused_before_anything_is_swiped(self):
        for bounds in ((0, 2230, 1080, 2290), (0, 2300, 1080, 2400)):      # under the keys; under the strip below them
            xml = screen(n("Button", bounds, text="Save", clickable="true"))
            r = self.ui(xml, "tap", "text=Save", STUB_IME=KEYBOARD)
            self.assertNoInput(f"{bounds}: the swipe itself starts on the keys")
            self.refuses(r, "hide-keyboard")


def field(shown="{{FIELD}}", **attrs):
    return screen(n("EditText", (40, 400, 1040, 900), text=shown, clickable="true", focused="true", **attrs))


class Clearing(Screen):
    """`clear` said "cleared" without reading the field, and `type` then found its text inside the leftovers."""

    def left(self, **over):
        r = self.ui(field(), "dump", **over)
        return r.stdout

    def test_a_long_text_is_cleared_whole(self):
        note = {"STUB_FIELD": "QA_Note " * 15}
        self.passes(self.ui(field(), "clear", **note))
        self.assertNotIn("QA_Note", self.left(**note))

    def test_every_line_is_cleared(self):
        note = {"STUB_FIELD": "QA_Line1\nQA_Line2\nQA_Line3"}
        self.passes(self.ui(field(), "clear", **note))
        self.assertNotIn("QA_Line", self.left(**note))

    def test_a_field_that_still_holds_text_is_not_cleared(self):
        r = self.ui(field(), "clear", STUB_FIELD="QA_Note " * 15, STUB_FIELD_KEYS=10)
        self.refuses(r, "NOT cleared")

    def test_a_hint_is_not_text_that_was_left_behind(self):
        # An empty field dumps its hint as its text.
        for held in ("", "My Title"):
            self.fresh()
            r = self.ui(field(), "clear", STUB_FIELD=held, STUB_HINT="Title")
            self.passes(r)
            self.assertSaid(r, "hint")

    def test_a_password_left_in_the_field_is_not_printed(self):
        r = self.ui(field("QAsecret", password="true"), "clear")
        self.assertNotIn("QAsecret", r.stdout + r.stderr)


TWO_SWITCHES = screen(text("Wi-Fi only", (40, 200, 600, 300)), switch(200, 300, True),
                      text("Share usage data", (40, 400, 600, 500)), switch(400, 500, False))


class WhichSwitch(Screen):
    """Rows with no node of their own: every label and every switch is a child of the same parent."""

    def test_a_label_answers_for_the_switch_on_its_own_row(self):
        # It took the first switch of the parent: `--expect on` passed for a switch that is off.
        r = self.ui(TWO_SWITCHES, "state", "text=Share usage data", "--expect", "on")
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        self.passes(self.ui(TWO_SWITCHES, "state", "text=Share usage data", "--expect", "off"))
        self.passes(self.ui(TWO_SWITCHES, "state", "text=Wi-Fi only", "--expect", "on"))

    def test_dump_says_the_label_of_the_same_row(self):
        r = self.ui(TWO_SWITCHES, "dump")
        self.assertSaid(r, 'off (no label; beside "Share usage data")')
        self.assertSaid(r, 'ON (no label; beside "Wi-Fi only")')

    def test_a_selector_that_is_two_different_switches_is_refused(self):
        xml = screen(text("Sync photos", (40, 200, 600, 300)), switch(200, 300, True),
                     text("Sync files", (40, 400, 600, 500)), switch(400, 500, False))
        r = self.ui(xml, "state", "text~=sync", "--expect", "on")
        self.refuses(r, "2 different switches")

    def test_a_title_above_its_switch_is_not_given_the_wrong_one(self):
        # Title, description, and a switch centred on both, lower than the title.
        def setting(y, title, about, on):
            return text(title, (40, y, 600, y + 50)) + text(about, (40, y + 50, 600, y + 220)) + switch(y + 70, y + 170, on)
        xml = screen(setting(200, "A", "about a", True), setting(500, "B", "about b", False))
        r = self.ui(xml, "state", "text=B", "--expect", "on")
        self.refuses(r, "2 switches beside it, none on its row")
        self.passes(self.ui(xml, "state", "text=about b", "--expect", "off"))

    def test_dump_names_no_neighbour_when_none_is_on_the_row(self):
        xml = screen(text("Header", (40, 200, 600, 300)), switch(400, 500, False))
        self.assertNotIn("Header\")", self.ui(xml, "dump").stdout)

    def test_the_only_switch_beside_a_label_is_still_its_switch(self):
        xml = screen(n("LinearLayout", (0, 200, 1080, 500), text("Dark theme", (40, 200, 600, 280)), switch(320, 420, True)))
        self.passes(self.ui(xml, "state", "text=Dark theme", "--expect", "on"))

    def test_a_row_that_is_the_switch_and_holds_another_is_one_switch(self):
        xml = screen(n("View", (0, 200, 1080, 300), text("Dark theme", (40, 200, 600, 300)), switch(200, 300, True),
                       checkable="true", checked="true", clickable="true", rid="x:id/row"))
        xml = xml.replace("<node", '<node resource-id="x:id/section"', 1).replace('resource-id="" ', "", 1)
        for sel in ("text=Dark theme", "id=row", "id=section"):
            self.passes(self.ui(xml, "state", sel, "--expect", "on"))


def of(pkg, label):
    return screen(text(label, (0, 0, 200, 200), package=pkg), package=pkg)


class AnAppThatIsNotThere(Screen):
    """Nothing is on a screen the app has left. That is a crash to the launcher, not a pass."""

    def test_absent_is_not_proven_by_a_launcher(self):
        for args in (("assert", "text=Sync failed", "--absent"), ("wait", "text=Saving", "--gone", "--timeout", "2")):
            r = self.ui(of(LAUNCHER, "Chrome"), *args, STUB_FRONT=LAUNCHER)
            self.assertNotEqual(0, r.returncode, r.stdout + r.stderr)
            self.assertSaid(r, "UNPROVEN")
            self.assertSaid(r, LAUNCHER)

    def test_nor_by_an_empty_tree(self):
        r = self.ui("<hierarchy rotation=\"0\"></hierarchy>", "assert", "text=Sync failed", "--absent")
        self.refuses(r, "UNPROVEN")

    def test_a_permission_dialog_with_the_app_behind_it_is_still_the_app(self):
        dialog = {"STUB_DUMP_WINDOWS": self.with_dump(screen(text("Home", (0, 0, 300, 100))), "windows.xml")}
        for args in (("assert", "text=Sync failed", "--absent"), ("wait", "text=Saving", "--gone", "--timeout", "2")):
            self.passes(self.ui(of("com.android.permissioncontroller", "Allow"), *args, **dialog))

    def test_the_app_named_with_pkg_is_the_app(self):
        r = self.ui(of("com.other.app", "Hi"), "--pkg", "com.other.app", "assert", "text=Sync failed", "--absent")
        self.passes(r)

    def test_any_app_says_leaving_was_the_point(self):
        self.passes(self.ui(of(LAUNCHER, "Chrome"), "assert", "text=Sync failed", "--absent", "--any-app"))

    def test_a_match_in_another_app_is_present_and_says_whose_it_is(self):
        for args in (("assert", "text=QA App"), ("wait", "text=QA App", "--timeout", "2")):
            r = self.ui(of(LAUNCHER, "QA App"), *args)
            self.passes(r)
            self.assertSaid(r, f"belongs to {LAUNCHER}")

    def test_a_timeout_of_zero_looks_once(self):
        home = screen(text("Home", (0, 100, 900, 200)))
        self.passes(self.ui(home, "wait", "text=Home", "--timeout", "0"))

    def test_a_timeout_of_zero_is_not_a_traceback(self):
        home = screen(text("Home", (0, 100, 900, 200)))
        r = self.ui(home, "wait", "text=Home", "--gone", "--timeout", "0")
        self.assertNotIn("Traceback", r.stderr)
        self.refuses(r, "TIMEOUT")


class NothingWasRead(Screen):
    def test_a_screen_with_nothing_to_check_is_not_clean(self):
        # A splash, a map, a game: "0 warnings" over a canvas that exposes nothing at all.
        for child in (n("SurfaceView", FULL), n("ProgressBar", (500, 1100, 580, 1180))):
            r = self.ui(screen(child), "a11y")
            self.assertNotEqual(0, r.returncode, r.stdout + r.stderr)
            self.assertSaid(r, "UNPROVEN")

    def test_a_screen_that_only_shows_a_text_is_checked_and_says_how_much_that_was(self):
        r = self.ui(screen(text("Nothing here yet", (0, 100, 900, 200))), "a11y")
        self.passes(r)
        self.assertSaid(r, "a11y: 0 warnings")
        self.assertSaid(r, "0 controls checked")

    EXPIRED = screen(text("Session expired", (0, 100, 900, 200)))

    def test_a_watch_that_lost_reads_prints_what_it_saw_and_is_not_complete(self):
        r = self.ui(self.EXPIRED, "watch", "12", STUB_BUSY_AFTER=2)
        self.assertSaid(r, "Session expired")
        self.assertNotEqual(0, r.returncode)
        self.assertSaid(r, "incomplete")
        r = self.ui(self.EXPIRED, "watch", "12", "--until", "text=Saved", STUB_BUSY_AFTER=2)
        self.assertNotEqual(0, r.returncode)
        self.assertNotIn("never appeared", r.stdout + r.stderr, "nobody was looking all the time")

    def test_a_short_animation_does_not_end_the_watch(self):
        r = self.ui(self.EXPIRED, "watch", "30", "--until", "text=Session expired", STUB_BUSY=4)
        self.passes(r)
        self.assertSaid(r, "appeared: text=Session expired")

    def test_a_message_that_was_not_there_never_appeared(self):
        self.refuses(self.ui(self.EXPIRED, "watch", "0.1", "--until", "text=Saved"), "never appeared")

    def test_a_watch_still_refuses_a_prefix_that_is_two_apps(self):
        self.write_config(android={"package": PKG, "packagePrefix": "com.example"})
        r = self.ui(self.EXPIRED, "watch", "3", STUB_PACKAGES="com.example.app,com.example.other")
        self.refuses(r, "matches 2 installed packages")
        self.assertNotIn("Session expired", r.stdout)


class GivingTheDeviceBack(Screen):
    """What a campaign turned on the device goes back to what it was, and "changed" is what was read after."""

    # Not `emulator-5554`: what was there is kept per AVD, the AVD is read from this computer's process list,
    # and the fake emulator of another test took that serial half way through one of these (seen).
    SERIAL = "QA0STUB0PHONE"

    def write_config(self, **over):
        super().write_config(**dict({"devices": {"phone": self.SERIAL}}, **over))

    def env(self, **over):
        return super().env(**dict({"STUB_SERIAL": self.SERIAL}, **over))

    def settings(self, key, **over):
        """What the stub device holds now, asked the way anybody would."""
        space, name = key.split()
        r = subprocess.run([self.adb, "shell", "settings", "get", space, name], capture_output=True, text=True,
                           env=self.env(**over))
        return r.stdout.strip()

    def night(self, **over):
        r = subprocess.run([self.adb, "shell", "cmd", "uimode", "night"], capture_output=True, text=True, env=self.env(**over))
        return r.stdout.strip()

    def test_rotate_auto_lets_the_screen_turn_again(self):
        # `natural` pins the screen at 0: the next person to pick the device up had auto-rotate off.
        self.passes(self.run_ui("rotate", "natural"))
        self.assertEqual("0", self.settings("system accelerometer_rotation"))
        r = self.run_ui("rotate", "auto")
        self.passes(r)
        self.assertEqual("1", self.settings("system accelerometer_rotation"))
        self.assertIn("shell wm user-rotation free", self.adb_calls())

    def test_an_auto_rotate_that_stayed_off_is_not_given_back(self):
        r = self.run_ui("rotate", "auto", STUB_SETTINGS='{"system accelerometer_rotation": "0"}', STUB_SETTINGS_STUCK=1)
        self.refuses(r, "auto-rotate is still off")

    def test_demo_off_puts_the_permission_for_it_back(self):
        for before in ("null", "0", "1"):
            self.fresh()
            was = {"STUB_SETTINGS": '{"global sysui_demo_allowed": "%s"}' % before}
            self.passes(self.run_ui("demo", "on", **was))
            self.assertEqual("1", self.settings("global sysui_demo_allowed", **was))
            self.passes(self.run_ui("demo", "off", **was))
            self.assertEqual(before, self.settings("global sysui_demo_allowed", **was))

    def test_fontscale_is_read_back_and_reset_restores_what_was_there(self):
        was = {"STUB_SETTINGS": '{"system font_scale": "1.15"}'}
        r = self.run_ui("fontscale", "1.5", **was)
        self.passes(r)
        self.assertSaid(r, "1.15 → 1.5")
        self.passes(self.run_ui("fontscale", "2", **was))             # and 1.5 is not what was there
        self.assertEqual("2.0", self.settings("system font_scale", **was))
        self.passes(self.run_ui("fontscale", "reset", **was))
        self.assertEqual("1.15", self.settings("system font_scale", **was))

    def test_a_font_scale_that_was_never_set_goes_back_to_unset(self):
        self.passes(self.run_ui("fontscale", "2.0"))
        self.passes(self.run_ui("fontscale", "reset"))
        self.assertEqual("null", self.settings("system font_scale"))
        # Not the word "null" stored as a font size, which would read back the same.
        self.assertIn("shell settings delete system font_scale", self.adb_calls())

    def test_what_somebody_set_by_hand_in_between_is_the_new_original(self):
        self.passes(self.run_ui("fontscale", "2.0"))
        subprocess.run([self.adb, "shell", "settings", "put", "system", "font_scale", "1.3"], env=self.env())
        self.passes(self.run_ui("fontscale", "1.5"))
        self.passes(self.run_ui("fontscale", "reset"))
        self.assertEqual("1.3", self.settings("system font_scale"))

    def test_night_is_read_back_and_reset_restores_what_was_there(self):
        for before in ("auto", "yes", "no"):
            self.fresh()
            for state, is_now in (("on", "yes"), ("off", "no"), ("on", "yes")):
                self.passes(self.run_ui("night", state, STUB_NIGHT=before))
                self.assertEqual("Night mode: " + is_now, self.night(STUB_NIGHT=before))
            self.passes(self.run_ui("night", "reset", STUB_NIGHT=before))
            self.assertEqual("Night mode: " + before, self.night(STUB_NIGHT=before))

    def test_a_device_that_did_not_change_is_refused(self):
        for args in (("fontscale", "2.0"), ("night", "on"), ("demo", "on")):
            r = self.run_ui(*args, STUB_SETTINGS_STUCK=1)
            self.refuses(r, "did NOT change")

    def test_a_reset_with_nothing_to_restore_changes_nothing_and_says_so(self):
        for name in ("fontscale", "night"):
            r = self.run_ui(name, "reset")
            self.passes(r)
            self.assertSaid(r, "nothing to put back")
        self.assertEqual([], [c for c in self.adb_calls() if "settings put" in c or "uimode night " in c])

    def test_a_managed_device_keeps_its_font_and_its_theme(self):
        self.write_config(managedDevices=["phone"])
        for args in (("fontscale", "2.0"), ("night", "on"), ("rotate", "auto")):
            self.refuses(self.run_ui(*args), "managedDevices")
        self.assertEqual([], [c for c in self.adb_calls() if "settings" in c or "uimode" in c or "rotation" in c])

    def test_releasing_the_device_does_not_lose_what_was_there(self):
        self.passes(self.run_ui("fontscale", "2.0"))
        self.passes(self.run_ui("release", "--force"))                # which deletes every claim it finds
        self.passes(self.run_ui("fontscale", "reset"))
        self.assertEqual("null", self.settings("system font_scale"))

    def test_a_font_nobody_could_use_is_a_typo(self):
        for value in ("20", "nan", "big"):
            self.assertNotEqual(0, self.run_ui("fontscale", value).returncode, value)
        self.assertEqual([], [c for c in self.adb_calls() if "settings put" in c])


class AStuckAdb(Screen):
    def test_nobody_is_told_to_kill_the_adb_server(self):
        # It cuts the device of every other campaign on the computer, and GOTCHAS forbids it: the message that
        # is read at that moment said to do it.
        code = ("import subprocess, sys; sys.path.insert(0, %r); import ui\n"
                "def stuck(cmd, **kw): raise subprocess.TimeoutExpired(cmd, kw.get('timeout'))\n"
                "ui.subprocess.run = stuck\nui.require_device()" % os.path.dirname(UI))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env())
        self.refuses(r, "did not answer in 20s")
        self.assertSaid(r, "Do NOT run `adb kill-server`")


if __name__ == "__main__":
    unittest.main()

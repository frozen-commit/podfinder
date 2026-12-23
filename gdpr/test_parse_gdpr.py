"""Tests for the rows that the export writes without quoting. All rows are made up.

Run from the gdpr folder:
    python -m unittest
"""
import unittest

from parse_gdpr import check, free_text_rows

HEADER = "uuid,modified at,podcast,published at,title,url"
FIXED = "ep-1,1700000000000,pod-1,2023-11-14"
URL = "https://example.com/a.mp3"


def read(*rests):
    return free_text_rows("\n".join([HEADER] + [f"{FIXED},{r}" for r in rests]))


class FreeTextRows(unittest.TestCase):
    def assert_row(self, rest, title, url):
        rows, _ = read(rest)
        self.assertEqual(rows, [{"uuid": "ep-1", "modified at": "1700000000000", "podcast": "pod-1",
                                 "published at": "2023-11-14", "title": title, "url": url}])

    def test_plain_row(self):
        self.assert_row(f"Title,{URL}", "Title", URL)
        self.assertEqual(read(f"Title,{URL}")[1], [])

    def test_commas_in_title(self):
        self.assert_row(f"One, two,three, four,{URL}", "One, two,three, four", URL)

    def test_comma_in_url(self):
        self.assert_row(f"Title,{URL}?ids=1,2", "Title", f"{URL}?ids=1,2")

    def test_commas_in_title_and_url(self):
        self.assert_row(f"One, two,{URL}?ids=1,2", "One, two", f"{URL}?ids=1,2")

    def test_title_ends_with_comma(self):
        self.assert_row(f"Title,,{URL}", "Title,", URL)

    def test_row_without_url(self):
        self.assert_row("One, two,", "One, two", "")    # empty url field
        self.assert_row("Title", "Title", "")           # no url field at all
        self.assertIn("no http url", read("One, two,")[1][0])

    def test_unbalanced_quote_does_not_swallow_the_next_row(self):
        rows, _ = read(f'"One, two,{URL}', f"Next,{URL}")
        self.assertEqual([r["title"] for r in rows], ['"One, two', "Next"])

    def test_title_with_http(self):
        self.assert_row(f"https://example.com is down,{URL}", "https://example.com is down", URL)
        self.assert_row(f"One,httpd and more,{URL}", "One,httpd and more", URL)
        self.assert_row(f"See, https://example.com,{URL}", "See, https://example.com", URL)

    def test_two_possible_urls_use_the_first_and_warn(self):
        self.assert_row(f"Title,{URL},https://example.org/b", "Title", f"{URL},https://example.org/b")
        self.assertIn("more than one", read(f"Title,{URL},https://example.org/b")[1][0])

    def test_short_row_is_skipped_with_a_warning(self):
        rows, warnings = free_text_rows(f"{HEADER}\nsecond half of a title,{URL}\n{FIXED},Title,{URL}")
        self.assertEqual(len(rows), 1)
        self.assertIn("1 rows are too short", warnings[0])

    def test_new_column_after_url_stops_the_run(self):
        problems = check({"Podcasts": "uuid,deleted?",
                          "Episodes": "uuid,playing status,played up to,duration,starred,deleted?",
                          "History": HEADER + ",new", "Up Next": HEADER})
        self.assertEqual(len(problems), 1)
        self.assertIn("title, url", problems[0])


if __name__ == "__main__":
    unittest.main()

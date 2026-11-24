import os
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "app"))

import parsers  # noqa: E402
import payload as P  # noqa: E402


def col_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        name = chr(65 + rem) + name
    return name


def make_xlsx(path: str, rows) -> None:
    sheet_rows = []
    for row_index, row in enumerate(rows, 1):
        cells = []
        for col_index, value in enumerate(row):
            ref = "%s%d" % (col_name(col_index), row_index)
            if isinstance(value, (int, float)):
                cells.append('<c r="%s"><v>%s</v></c>' % (ref, value))
            else:
                text = str(value).replace("&", "&amp;").replace("<", "&lt;")
                cells.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, text))
        sheet_rows.append('<row r="%d">%s</row>' % (row_index, "".join(cells)))
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>%s</sheetData></worksheet>" % "".join(sheet_rows)
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml",
                         '<?xml version="1.0" encoding="UTF-8"?>'
                         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="xml" ContentType="application/xml"/>'
                         '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                         '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                         "</Types>")
        archive.writestr("_rels/.rels",
                         '<?xml version="1.0" encoding="UTF-8"?>'
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                         "</Relationships>")
        archive.writestr("xl/workbook.xml",
                         '<?xml version="1.0" encoding="UTF-8"?>'
                         '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels",
                         '<?xml version="1.0" encoding="UTF-8"?>'
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                         "</Relationships>")
        archive.writestr("xl/worksheets/sheet1.xml", sheet)


class ParserTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ws-parse-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text, encoding="utf-8"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding=encoding) as fh:
            fh.write(text)
        return path

    def test_wide_csv_with_missing_and_zero(self):
        path = self.write("wide.csv",
                          "time,140,127,130\n"
                          "2026-09-02 00:10:00,3.0,999,0.0\n"
                          "2026-09-02 00:00:00,1.0,2.0,0.5\n")
        data = parsers.parse_file(path, "dbs_wide", {"time_col": "time"})
        self.assertEqual(data["kind"], "dbs")
        self.assertEqual(data["times"], ["2026-09-02 00:00:00", "2026-09-02 00:10:00"])
        self.assertEqual(data["heights"], [127.0, 130.0, 140.0])
        self.assertEqual(data["metrics"]["wind"][0], [2.0, 0.5, 1.0])
        self.assertEqual(data["metrics"]["wind"][1], [999.0, 0.0, 3.0])
        self.assertEqual(data["stats"]["missing"], 1)
        self.assertEqual(data["stats"]["missing_rate"], round(1 / 6, 4))

    def test_gbk_csv_and_sniffing(self):
        text = "时间,10,20\n2026-09-01 00:00:00,1,2\n2026-09-01 00:10:00,3,4\n"
        path = self.write("gbk.csv", text, encoding="gbk")
        preview = parsers.preview_file(path)
        self.assertIn(preview["encoding"], ("gb18030", "gbk"))
        data = parsers.parse_file(path, "dbs_wide", {"time_col": "时间"})
        self.assertEqual(len(data["times"]), 2)
        self.assertEqual(data["heights"], [10.0, 20.0])

    def test_long_csv(self):
        path = self.write("long.csv",
                          "t,h,v\n2026-09-02 00:00:00,127,1.5\n"
                          "2026-09-02 00:00:00,130,2.5\n"
                          "2026-09-02 00:10:00,127,3.5\n")
        data = parsers.parse_file(path, "dbs_long",
                                  {"time_col": "t", "height_col": "h", "value_col": "v"})
        self.assertEqual(data["times"], ["2026-09-02 00:00:00", "2026-09-02 00:10:00"])
        self.assertEqual(data["heights"], [127.0, 130.0])
        self.assertEqual(data["metrics"]["wind"][0], [1.5, 2.5])
        self.assertEqual(data["metrics"]["wind"][1], [3.5, 999.0])

    def test_scan_csv(self):
        path = self.write("scan.csv",
                          "azimuth,distance,value\n"
                          "0,300,1\n0,450,2\n90,300,3\n90,450,4\n")
        data = parsers.parse_file(path, "scan",
                                  {"azimuth_col": "azimuth", "distance_col": "distance",
                                   "value_col": "value", "pitch": 2.5})
        self.assertEqual(data["azimuths"], [0.0, 90.0])
        self.assertEqual(data["gates"], [300.0, 450.0])
        self.assertEqual(data["metrics"]["wind"][1], [3.0, 4.0])
        self.assertEqual(data["pitch"], 2.5)

    def test_series_csv(self):
        path = self.write("series.csv",
                          "time,temp,hum\n2026-09-02 00:00:00,21.5,60\n2026-09-02 00:10:00,21.8,61\n")
        data = parsers.parse_file(path, "series", {"time_col": "time",
                                                   "value_cols": ["temp", "hum"]})
        self.assertEqual(data["kind"], "series")
        self.assertEqual(data["series"]["temp"], [21.5, 21.8])
        self.assertEqual(data["series"]["hum"], [60.0, 61.0])

    def test_xlsx(self):
        path = os.path.join(self.tmp, "book.xlsx")
        make_xlsx(path, [["time", "127", "130"],
                         ["2026-09-02 00:00:00", 1, 2],
                         ["2026-09-02 00:10:00", 3, 4]])
        preview = parsers.preview_file(path)
        self.assertEqual(preview["headers"], ["time", "127", "130"])
        data = parsers.parse_file(path, "dbs_wide", {"time_col": "time"})
        self.assertEqual(data["heights"], [127.0, 130.0])
        self.assertEqual(data["metrics"]["wind"][1], [3.0, 4.0])

    def test_preview_suggestions(self):
        wide = self.write("w.csv", "time,10,20\n2026-09-02 00:00:00,1,2\n")
        self.assertEqual(parsers.preview_file(wide)["suggested"]["kind"], "dbs_wide")
        scan = self.write("s.csv", "azimuth,distance,value\n0,300,1\n")
        self.assertEqual(parsers.preview_file(scan)["suggested"]["kind"], "scan")
        series = self.write("p.csv", "time,temp\n2026-09-02 00:00:00,20\n")
        self.assertEqual(parsers.preview_file(series)["suggested"]["kind"], "series")

    def test_bad_height_header(self):
        path = self.write("bad.csv", "time,foo,bar\n2026-09-02 00:00:00,1,2\n")
        with self.assertRaises(parsers.ParseError):
            parsers.parse_file(path, "dbs_wide", {"time_col": "time"})

    def test_missing_rules(self):
        self.assertTrue(P.is_missing(999))
        self.assertTrue(P.is_missing("999"))
        self.assertTrue(P.is_missing(-1000))
        self.assertTrue(P.is_missing(""))
        self.assertTrue(P.is_missing("nan"))
        self.assertFalse(P.is_missing(0.0))
        self.assertFalse(P.is_missing("0"))

    def test_excel_serial_time(self):
        self.assertEqual(P.parse_time(45871.5), "2025-08-02 12:00:00")


if __name__ == "__main__":
    unittest.main()
import csv
import io
import json
import math
from pathlib import Path
import re
import unittest
import zipfile

from lamp_qa.analysis import DEFAULT_SETTINGS, analyze_bytes
from lamp_qa.ingest import parse_datetime, parse_number, read_table
from lamp_qa.reports import build_report, render_docx, render_html, render_pdf, report_docx, report_html, report_pdf

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "Lamps Operating History Examples"


def make_csv(*, count=37, uvis=None, age_reset=False):
    headers = [
        "Date", "Lamp-Id", "Lamp-Age [Hr]", "Lamp-UVIS [mA]",
        "Lamp-kW [kW]", "Lamp-Current [A]", "Lamp-Voltage [Volt]",
    ]
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)
    for index in range(count):
        day = 1 + (index * 5 // (24 * 60))
        minute = index * 5 % 60
        hour = index * 5 // 60 % 24
        month = 1 + (index * 5 // (24 * 60 * 28))
        date = f"2026-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:00"
        optical = uvis(index) if callable(uvis) else (uvis if uvis is not None else 15 + (index // 10) * 0.1)
        age = index if age_reset and index < count // 2 else max(0, index - count // 2) if age_reset else 50 + index // 12
        writer.writerow([date, "1", age, optical, 3.0, 9.8, 305])
    return output.getvalue().encode()


class IngestionTests(unittest.TestCase):
    def test_day_first_and_decimal_comma(self):
        self.assertEqual(parse_datetime("26/11/2026 00:04").isoformat(sep=" "), "2026-11-26 00:04:00")
        self.assertEqual(parse_number("3,08"), 3.08)
        self.assertEqual(parse_number("1.234,5"), 1234.5)

    def test_csv_delimiter_and_column_mapping(self):
        content = b"Date;Lamp-Id;Lamp-UVIS [mA]\n26/11/2026 00:04;1;15,3\n"
        headers, rows = read_table("history.csv", content)
        self.assertEqual(headers, ["Date", "Lamp-Id", "Lamp-UVIS [mA]"])
        self.assertEqual(rows[0]["Lamp-Id"], "1")

    def test_xlsx_reference_file_is_readable(self):
        path = DATA / "4.xlsx"
        headers, rows = read_table(path.name, path.read_bytes())
        self.assertEqual(len(headers), 18)
        self.assertGreater(len(rows), 1000)
        self.assertIn("Lamp-UVIS [mA]", headers)

    def test_analysis_defaults_match_documented_configuration(self):
        configured = json.loads((ROOT / "config" / "default_settings.json").read_text(encoding="utf-8"))
        self.assertEqual(configured, DEFAULT_SETTINGS)


class AnalysisTests(unittest.TestCase):
    def test_operating_time_ignores_recorded_counter_reset(self):
        result = analyze_bytes("synthetic.csv", make_csv(count=25, age_reset=True))
        lamp = result["lamps"][0]
        self.assertAlmostEqual(lamp["reconstructed_operating_hours"], 2.0, places=2)
        self.assertEqual(lamp["age_counter_resets"], 1)
        self.assertEqual(lamp["physical_age"], "UNKNOWN")
        self.assertEqual(lamp["lifetime"]["status"], "NOT ESTIMABLE")

    def test_out_of_range_signal_is_not_used_for_trend(self):
        result = analyze_bytes("saturated.csv", make_csv(count=40, uvis=27.4))
        lamp = result["lamps"][0]
        self.assertEqual(lamp["optical"]["uvis_status"], "SUSPECTED SENSOR ISSUE")
        self.assertEqual(lamp["optical"]["uvis_excluded_out_of_range"], 40)
        self.assertEqual(lamp["stabilization"]["status"], "INDETERMINATE")
        self.assertEqual(lamp["qa_screening"], "HOLD / EXTEND TEST")

    def test_complementary_uvts_channels_follow_lamp_id(self):
        source = b"Date,Lamp-Id,Lamp-UVIS [mA],Lamp-UVTSA [mA],Lamp-UVTSB [mA],Lamp-kW [kW]\n"
        source += (
            b"2026-01-01 00:00:00,1,15,15,18,3\n"
            b"2026-01-01 00:00:00,2,15,15,18,3\n"
            b"2026-01-01 00:05:00,1,15,15,18,3\n"
            b"2026-01-01 00:05:00,2,15,15,18,3\n"
        )
        result = analyze_bytes("uvts.csv", source)
        lamp1, lamp2 = result["lamps"]
        self.assertEqual(lamp1["optical"]["uvts_raw_ma_median"], 15)
        self.assertEqual(lamp2["optical"]["uvts_raw_ma_median"], 18)

    def test_user_confirmations_are_validated_and_recorded(self):
        with self.assertRaisesRegex(ValueError, "Enter the confirmed physical"):
            analyze_bytes("synthetic.csv", make_csv(), metadata={"physical_age_known": True})
        with self.assertRaisesRegex(ValueError, "finite number"):
            analyze_bytes("synthetic.csv", make_csv(), metadata={"initial_physical_age_hours": "unknown"})
        result = analyze_bytes(
            "synthetic.csv",
            make_csv(count=25),
            metadata={"initial_physical_age_hours": 120, "rated_power_kw": 3.2},
        )
        self.assertEqual(result["metadata"]["initial_physical_age_hours"], 120)
        self.assertEqual(result["lamps"][0]["nominal_power_source"], "operator-supplied rated kW")
        self.assertEqual(result["lamps"][0]["lifetime"]["status"], "NOT ESTIMABLE")
        self.assertIn("recording begins after", result["lamps"][0]["stabilization"]["nominal_100h_assessment"])
        self.assertEqual(result["lamps"][0]["qa_screening"], "HOLD / EXTEND TEST")

    def test_flat_quantized_signal_does_not_imply_infinite_lifetime(self):
        result = analyze_bytes(
            "flat.csv",
            make_csv(count=601, uvis=15.0),
            metadata={"initial_physical_age_hours": 100, "calibration_verified": True},
        )
        lifetime = result["lamps"][0]["lifetime"]
        self.assertEqual(lifetime["status"], "NOT ESTIMABLE")
        self.assertIsNone(lifetime["l80_service_hours"])
        self.assertNotIn(result["lamps"][0]["stabilization"]["status"], {"STABILIZED", "STABLE FROM START"})

    def test_default_lifetime_rate_threshold(self):
        expected = -math.log(0.8) / 4000
        self.assertAlmostEqual(
            -math.log(DEFAULT_SETTINGS["minimum_retention"]) / DEFAULT_SETTINGS["service_lifetime_hours"],
            expected,
        )

    def test_reference_files_analyze_without_claiming_lifetime(self):
        for name in ("1.csv", "2.csv", "3.csv", "4.xlsx"):
            with self.subTest(name=name):
                result = analyze_bytes(name, (DATA / name).read_bytes())
                self.assertEqual(result["summary"]["lamp_count"], 2)
                self.assertTrue(all(lamp["lifetime"]["status"] == "NOT ESTIMABLE" for lamp in result["lamps"]))

    def test_persistent_optical_step_is_flagged_and_splits_chart(self):
        def stepped(index):
            return 15.0 if index < 36 else 12.0
        result = analyze_bytes("step.csv", make_csv(count=80, uvis=stepped))
        lamp = result["lamps"][0]
        events = [event for event in lamp["events"] if event["event"] == "UNEXPLAINED OPTICAL DISCONTINUITY"]
        self.assertTrue(events)
        self.assertTrue(lamp["series"]["markers"]["discontinuities"])
        self.assertEqual(len({point["seg"] for point in lamp["series"]["optical"]}), 2)


def hourly_signal(function, hours, *, noise=0.0, step=0.01, seed=7):
    import random
    rng = random.Random(seed)

    def uvis(index):
        value = function(index * 5 / 60) + rng.gauss(0, noise)
        return round(round(value / step) * step, 4)
    return make_csv(count=int(hours * 12) + 1, uvis=uvis)


class StabilizationTests(unittest.TestCase):
    def status(self, content, **settings):
        lamp = analyze_bytes("synthetic.csv", content, settings=settings or None)["lamps"][0]
        return lamp, lamp["stabilization"]

    def test_transient_with_persistent_aging_is_not_stabilized(self):
        # Burn-in transient plus 6 %/100 h ongoing loss: looks flattening but keeps degrading.
        content = hourly_signal(lambda t: 4 + 10 * (0.85 + 0.15 * math.exp(-t / 30)) * math.exp(-0.0006 * t), 180, noise=0.04)
        lamp, stab = self.status(content)
        self.assertEqual(stab["status"], "NOT STABILIZED")
        self.assertGreater(-stab["current_rate_percent_per_100h"], 3)
        self.assertEqual(lamp["qa_screening"], "HOLD / EXTEND TEST")
        self.assertTrue(any("Do not release" in text for text in lamp["recommendations"]))

    def test_true_plateau_after_transient_is_stabilized(self):
        content = hourly_signal(lambda t: 4 + 10 * (1 + 0.2 * math.exp(-t / 12)), 200, noise=0.04)
        _, stab = self.status(content)
        self.assertEqual(stab["status"], "STABILIZED")
        low, high = stab["current_rate_ci95_percent_per_100h"]
        self.assertLess(high, 1)
        self.assertGreater(low, -1)
        self.assertIsNotNone(stab["estimated_onset_hours"])

    def test_converging_transient_is_stabilizing_with_projection(self):
        content = hourly_signal(lambda t: 4 + 10 * (1 + 0.3 * math.exp(-t / 50)), 130, noise=0.03)
        _, stab = self.status(content)
        self.assertEqual(stab["status"], "STABILIZING")
        self.assertIsNotNone(stab["additional_test_hours"])
        self.assertGreater(stab["projected_stabilization_hours"], 130)

    def test_coarse_quantization_cannot_resolve_a_tight_limit(self):
        # 0.1 mA steps on 14 mA over 80 h cannot resolve +/-0.5 %/100 h.
        content = hourly_signal(lambda t: 14.0, 80, step=0.1)
        _, stab = self.status(content, stabilization_max_loss_rate_percent_per_100h=0.5)
        self.assertEqual(stab["status"], "INDETERMINATE")
        self.assertTrue(stab["current_rate_quantization_limited"])

    def test_flat_quantized_signal_resolves_default_limit(self):
        content = hourly_signal(lambda t: 14.0, 200, step=0.1)
        _, stab = self.status(content)
        self.assertEqual(stab["status"], "STABLE FROM START")
        low, high = stab["current_rate_ci95_percent_per_100h"]
        self.assertLess(high - low, 4 * DEFAULT_SETTINGS["stabilization_max_loss_rate_percent_per_100h"])

    def test_manual_assessment_window_is_applied_and_validated(self):
        content = hourly_signal(lambda t: 4 + 10 * (1 + 0.2 * math.exp(-t / 12)), 200, noise=0.04)
        result = analyze_bytes("synthetic.csv", content, metadata={"assessment_start_hours": {"1": 120}})
        window = result["lamps"][0]["stabilization"]["assessment_window"]
        self.assertEqual(window["source"], "manual")
        self.assertAlmostEqual(window["start_hours"], 120, delta=1)
        self.assertEqual(result["metadata"]["assessment_start_hours"], {"1": 120.0})
        with self.assertRaises(ValueError):
            analyze_bytes("synthetic.csv", content, metadata={"assessment_start_hours": {"1": "abc"}})

    def test_stabilized_lamp_reports_bounded_optical_life_and_mtbf(self):
        content = hourly_signal(lambda t: 4 + 10 * (1 + 0.2 * math.exp(-t / 12)), 200, noise=0.04)
        result = analyze_bytes("synthetic.csv", content)
        reliability = result["lamps"][0]["reliability"]
        life = reliability["optical_life"]
        self.assertIsNotNone(life["l80_lower95_hours"])
        self.assertTrue(math.isfinite(life["l80_lower95_hours"]))
        bounds = reliability["statistical_mtbf"]["lower_bounds"]
        self.assertEqual([b["confidence"] for b in bounds], [0.6, 0.9])
        self.assertGreater(bounds[0]["mtbf_lower_bound_hours"], bounds[1]["mtbf_lower_bound_hours"])
        self.assertIn("reliability", result["summary"])

    def test_reference_file_4_passes(self):
        result = analyze_bytes("4.xlsx", (DATA / "4.xlsx").read_bytes())
        for lamp in result["lamps"]:
            self.assertEqual(lamp["stabilization"]["status"], "STABILIZED")
            low, high = lamp["stabilization"]["current_rate_ci95_percent_per_100h"]
            self.assertLess(high - low, 4 * DEFAULT_SETTINGS["stabilization_max_loss_rate_percent_per_100h"])
        self.assertNotEqual(result["summary"]["overall_screening"], "HOLD / EXTEND TEST")

    def test_reference_lamps_are_not_called_stabilized(self):
        for name in ("1.csv", "2.csv", "3.csv"):
            with self.subTest(name=name):
                result = analyze_bytes(name, (DATA / name).read_bytes())
                for lamp in result["lamps"]:
                    self.assertNotIn(lamp["stabilization"]["status"], {"STABILIZED", "STABLE FROM START"})


class ReportTests(unittest.TestCase):
    CREDIT = b"Mike Kertser, Atlantium Technologies 2026"

    @classmethod
    def setUpClass(cls):
        cls.synthetic = analyze_bytes("synthetic.csv", make_csv(count=25))
        cls.real = analyze_bytes("4.xlsx", (DATA / "4.xlsx").read_bytes())

    def assert_docx(self, docx):
        with zipfile.ZipFile(io.BytesIO(docx)) as archive:
            names = archive.namelist()
            self.assertIn("word/document.xml", names)
            self.assertIn(b"MP UV Lamp Quality Assurance", archive.read("word/document.xml"))
            footers = [archive.read(name) for name in names if name.startswith("word/footer")]
            self.assertTrue(any(self.CREDIT in footer for footer in footers))
            self.assertTrue(any(name.startswith("word/media/") for name in names))
            return sum(name.startswith("word/media/") for name in names)

    def assert_pdf(self, pdf):
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertIn(b"/Subtype /Image", pdf)
        self.assertIn(b"/Author (Mike Kertser, Atlantium Technologies)", pdf)
        return len(re.findall(rb"/Type /Page\b", pdf))

    def test_report_outputs_are_valid_packages(self):
        self.assert_docx(report_docx(self.synthetic))
        self.assertGreater(self.assert_pdf(report_pdf(self.synthetic)), 1)
        html = report_html(self.synthetic)
        self.assertIn(b"NOT ESTIMABLE", html)
        self.assertIn(self.CREDIT, html)

    def test_full_report_contains_branding_charts_and_tables(self):
        report = build_report(self.real)
        self.assertEqual(report.source_name, "4.xlsx")
        self.assertGreaterEqual(self.assert_docx(render_docx(report)), 6)
        self.assertGreaterEqual(self.assert_pdf(render_pdf(report)), 8)
        html = render_html(report)
        self.assertIn(self.CREDIT, html)
        self.assertGreaterEqual(html.count(b"data:image/png;base64,"), 6)
        self.assertGreaterEqual(html.count(b"<table"), 10)
        self.assertNotIn(b"<script", html.lower())


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import ThreadingHTTPServer
        import threading

        from lamp_qa.server import LampQAHandler

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), LampQAHandler)
        cls.server.daemon_threads = True
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def fetch(self, path, payload=None):
        import urllib.error
        import urllib.request

        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.headers, error.read()

    def test_branded_page_assets_and_security_headers(self):
        status, headers, body = self.fetch("/")
        self.assertEqual(status, 200)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertIn(b"Mike Kertser, Atlantium Technologies 2026", body)
        for asset in ("atlantium-logo.png", "alpha-numerical-logo.png"):
            self.assertIn(f"/assets/{asset}".encode(), body)
            status, headers, content = self.fetch(f"/assets/{asset}")
            self.assertEqual((status, headers["Content-Type"]), (200, "image/png"))
            self.assertTrue(content.startswith(b"\x89PNG"))
        self.assertEqual(self.fetch("/favicon.ico")[0], 200)
        for path in ("/assets/../server.py", "/assets/missing.png", "/server.py", "/../pyproject.toml"):
            self.assertEqual(self.fetch(path)[0], 404, path)

    def test_report_endpoint(self):
        analysis = analyze_bytes("synthetic run.csv", make_csv(count=25))
        status, headers, body = self.fetch("/api/report", {"analysis": analysis, "format": "html"})
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="lamp-qa-report-synthetic_run.html"')
        self.assertIn(b"NOT ESTIMABLE", body)
        self.assertEqual(self.fetch("/api/report", {"analysis": analysis, "format": "exe"})[0], 400)


if __name__ == "__main__":
    unittest.main()

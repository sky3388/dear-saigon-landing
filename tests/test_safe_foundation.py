from html.parser import HTMLParser
from pathlib import Path
import re
import unittest
import json


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "css" / "site.css").read_text(encoding="utf-8")
WATCHDOG = (ROOT / ".github" / "workflows" / "watchdog.yml").read_text(encoding="utf-8")
VERCEL = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.anchors = []
        self._href = None
        self._class = ""
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            attrs_d = dict(attrs)
            self._href = attrs_d.get("href", "")
            self._class = attrs_d.get("class", "")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            label = " ".join(" ".join(self._text).split())
            self.links.append((label, self._href))
            self.anchors.append(
                {"label": label, "href": self._href, "class": self._class}
            )
            self._href = None
            self._class = ""
            self._text = []


class SafeFoundationTests(unittest.TestCase):
    def test_transactional_language_is_fail_closed(self):
        prohibited = (
            "order online",
            "order direct",
            "ready in ~20 min",
            "no app fees",
            "25–30%",
            "buy 9, get your 10th free",
            "book catering",
            "checkout",
            "pay now",
        )
        lower = HTML.lower()
        for phrase in prohibited:
            self.assertNotIn(phrase.lower(), lower)
        self.assertIn("Online ordering is not enabled on this page.", HTML)

    def test_no_price_is_published(self):
        self.assertIsNone(re.search(r"\$\s*\d", HTML))

    def test_order_like_links_do_not_route_to_google(self):
        parser = LinkParser()
        parser.feed(HTML)
        for label, href in parser.links:
            if any(word in label.lower() for word in ("order", "checkout", "pay")):
                self.fail(f"transactional link remains: {label!r} -> {href!r}")

    def test_external_actions_are_limited_to_known_public_destinations(self):
        parser = LinkParser()
        parser.feed(HTML)
        allowed_external_prefixes = (
            "https://maps.google.com/?cid=7779167624269607469",
            "https://www.google.com/maps/dir/?api=1&destination=Dear+Saigon+",
            "https://instagram.com/dearsaigonburlington",
            "https://facebook.com/dearsaigonburlington",
            "tel:+19056338388",
        )
        for label, href in parser.links:
            if href.startswith(("http://", "https://", "tel:")):
                self.assertTrue(
                    href.startswith(allowed_external_prefixes),
                    f"unapproved external destination remains: {label!r} -> {href!r}",
                )

    def test_recorded_public_facts_are_present(self):
        self.assertIn("2405 Fairview St, Unit 3, Burlington, ON L7R 2E4", HTML)
        self.assertIn("Closed Mon", HTML)
        self.assertIn("Tue–Thu 11am–9pm", HTML)
        self.assertIn("Fri–Sat 11am–10pm", HTML)
        self.assertIn("Sun 11am–9pm", HTML)
        self.assertIn("tel:+19056338388", HTML)
        self.assertIn("menu.html", HTML)

    def test_live_status_does_not_ignore_holiday_or_temporary_exceptions(self):
        unsafe_runtime_claims = (
            "Checking hours",
            "Open now",
            "Closed — opens",
            "always has current hours",
            "<h3>Current hours</h3>",
        )
        for claim in unsafe_runtime_claims:
            self.assertNotIn(claim, HTML)
        self.assertIn("Regular schedule · holiday hours may differ", HTML)

    def test_takeout_availability_is_not_inferred_from_restaurant_hours(self):
        self.assertNotIn("Takeout follows the regular restaurant hours", HTML)
        self.assertIn("Call the restaurant to confirm current takeout availability", HTML)

    def test_customer_identity_and_internal_boundaries_are_preserved(self):
        self.assertIn("DEAR SAIGON", HTML)
        self.assertNotIn("America/Toronto", HTML)

    def test_structured_data_uses_only_scoped_public_facts(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        payload = json.loads(match.group(1))
        self.assertEqual(payload["name"], "Dear Saigon")
        self.assertIn(payload["telephone"], ("+19056338388", "+1-905-633-8388"))
        self.assertIn("2405 Fairview St", payload["address"]["streetAddress"])
        self.assertNotIn("priceRange", payload)

    def test_accessibility_baseline(self):
        self.assertIn('class="skip" href="#main"', HTML)
        self.assertIn('<main id="main" tabindex="-1">', HTML)
        self.assertIn("main, section[id] { scroll-margin-top: 5.5rem; }", CSS)
        self.assertIn('class="info-phone-link" href="tel:+19056338388"', HTML)
        self.assertIn(".info-phone-link { display: inline-flex; align-items: center; min-height: 44px;", CSS)

    def test_referenced_local_images_exist(self):
        for source in re.findall(r'<img[^>]+src="([^"]+)"', HTML):
            if source.startswith(("http://", "https://", "data:")):
                continue
            self.assertTrue((ROOT / source).is_file(), f"missing image: {source}")

    def test_below_fold_menu_images_are_lazy_and_dimensioned(self):
        menu_images = re.findall(
            r'<img[^>]+src="assets/menu/[^"]+"[^>]*>',
            HTML,
        )
        self.assertGreaterEqual(len(menu_images), 2)
        for tag in menu_images:
            self.assertIn('loading="lazy"', tag)
            self.assertIn('width="1200"', tag)
            self.assertIn('height="900"', tag)

    def test_native_menu_names_remain_without_prices(self):
        self.assertIn("Dear Saigon Pho", HTML)
        self.assertIn("Dear Saigon Platter", HTML)
        self.assertIsNone(re.search(r"\$\s*\d", HTML))

    def test_core_content_does_not_fail_hidden(self):
        self.assertIn(".reveal, .reveal.in { opacity: 1; transform: none; }", CSS)
        self.assertIn(".hero-copy > * { opacity: 1; animation: none; }", CSS)
        self.assertIn(".hero-media { opacity: 1; animation: none; }", CSS)

    def test_review_build_is_fail_closed_by_policy(self):
        self.assertIn("connect-src 'none'", HTML)
        self.assertIn("form-action 'none'", HTML)
        self.assertIn("This site does not take payments.", HTML)

    def test_watchdog_does_not_mislabel_google_listing_links_as_orders(self):
        self.assertNotIn("Order buttons still point to the Google listing", WATCHDOG)
        self.assertNotIn("30% apps", WATCHDOG)
        self.assertIn("Visit-only safety wording present", WATCHDOG)
        self.assertIn("This check does not authorize a Pages or DNS change.", WATCHDOG)

    def test_homepage_does_not_mount_live_hours_widgets(self):
        self.assertNotIn("data-hours-pill", HTML)
        self.assertNotIn("status-text", HTML)
        self.assertIn("status-pill is-schedule", HTML)
        self.assertIn("Regular weekly hours are shown below", HTML)

    def test_order_styled_homepage_ctas_are_not_google_destinations(self):
        parser = LinkParser()
        parser.feed(HTML)
        order_buttons = [
            a for a in parser.anchors if "btn-order" in a["class"].split()
        ]
        self.assertGreaterEqual(len(order_buttons), 3)
        allowed = ("tel:+19056338388", "menu.html", "index.html")
        for anchor in order_buttons:
            self.assertTrue(
                anchor["href"].startswith(allowed),
                f"order-styled CTA routes away from visit-only actions: "
                f"{anchor['label']!r} -> {anchor['href']!r}",
            )

    def test_content_security_policy_is_restrictive(self):
        csp = re.search(
            r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"',
            HTML,
        )
        self.assertIsNotNone(csp)
        policy = csp.group(1)
        for directive in (
            "default-src 'self'",
            "script-src 'self'",
            "connect-src 'none'",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'none'",
        ):
            self.assertIn(directive, policy)
        self.assertNotIn("*", policy)
        self.assertIn('name="referrer" content="strict-origin-when-cross-origin"', HTML)
        self.assertNotIn("<form", HTML.lower())
        external_scripts = re.findall(r'<script[^>]+src="([^"]+)"', HTML)
        self.assertEqual(external_scripts, ["js/site.js"])

    def test_json_ld_omits_monday_and_prices(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        days = []
        for spec in payload["openingHoursSpecification"]:
            value = spec["dayOfWeek"]
            days.extend(value if isinstance(value, list) else [value])
        self.assertNotIn("Monday", days)
        self.assertIn("Tuesday", days)
        self.assertIn("Sunday", days)
        self.assertNotIn("priceRange", payload)
        self.assertNotIn("acceptsReservations", payload)

    def test_watchdog_keeps_analytics_and_order_destination_checks(self):
        self.assertIn(
            "posthog|google-analytics|assets.emergent.sh|session.?record",
            WATCHDOG,
        )
        self.assertIn(
            r"stripe|clover\.com|doordash|ubereats|skipthedishes",
            WATCHDOG,
        )
        order_grep = re.search(
            r"grep -Eiq '([^']+)' /tmp/p\.html",
            WATCHDOG,
        )
        self.assertIsNotNone(order_grep)
        self.assertNotIn("order online", order_grep.group(1).lower())

    def test_watchdog_dns_observation_does_not_open_alerts(self):
        self.assertNotIn("add it under repo Settings", WATCHDOG)
        self.assertNotIn("time to set it as the GitHub Pages custom domain", WATCHDOG)
        alert_lines = [
            line for line in WATCHDOG.splitlines() if "alerts=" in line
        ]
        joined = "\n".join(alert_lines)
        self.assertNotIn("$DOMAIN", joined)
        self.assertNotIn("Pages", joined)
        self.assertIn(
            "No action is authorized by this check.",
            WATCHDOG,
        )

    def test_deploy_headers_remain_fail_closed(self):
        header_map = {
            item["key"]: item["value"]
            for item in VERCEL["headers"][0]["headers"]
        }
        self.assertEqual(
            header_map["Access-Control-Allow-Origin"],
            "https://dearsaigon.com",
        )
        self.assertNotEqual(header_map["Access-Control-Allow-Origin"], "*")
        self.assertEqual(header_map["X-Content-Type-Options"], "nosniff")
        self.assertEqual(header_map["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(
            header_map["Referrer-Policy"],
            "strict-origin-when-cross-origin",
        )
        self.assertIn("camera=()", header_map["Permissions-Policy"])
        self.assertIn("microphone=()", header_map["Permissions-Policy"])
        self.assertIn("geolocation=()", header_map["Permissions-Policy"])

    def test_concept_phone_page_stays_isolated_and_non_transactional(self):
        phone = (ROOT / "phone-ai.html").read_text(encoding="utf-8")
        menu = (ROOT / "menu.html").read_text(encoding="utf-8")
        self.assertNotIn("phone-ai.html", HTML)
        self.assertNotIn("phone-ai.html", menu)
        self.assertIn('name="robots" content="noindex,nofollow"', phone)
        self.assertIn("Concept preview", phone)
        self.assertIn("not a live product", phone.lower())
        self.assertNotIn("<form", phone.lower())
        self.assertNotIn("data-hours-pill", phone)
        self.assertNotIn("Checking hours", phone)
        self.assertNotIn("Open now", phone)
        blob = phone.lower()
        for banned in (
            "stripe",
            "checkout",
            "add to cart",
            "order online",
            "clover.com",
            "doordash",
            "ubereats",
            "skipthedishes",
        ):
            self.assertNotIn(banned, blob, banned)
        parser = LinkParser()
        parser.feed(phone)
        allowed = (
            "index.html",
            "tel:+19056338388",
            "https://maps.google.com/?q=2405+Fairview+St+Burlington",
        )
        for label, href in parser.links:
            if not href:
                continue
            self.assertTrue(
                href.startswith(allowed),
                f"concept page leaks destination: {label!r} -> {href!r}",
            )
        self.assertEqual(re.findall(r'<script[^>]+src="([^"]+)"', phone), [])

    def test_menu_order_styled_ctas_are_phone_only(self):
        menu = (ROOT / "menu.html").read_text(encoding="utf-8")
        parser = LinkParser()
        parser.feed(menu)
        order_buttons = [
            a for a in parser.anchors if "btn-order" in a["class"].split()
        ]
        self.assertGreaterEqual(len(order_buttons), 2)
        for anchor in order_buttons:
            self.assertTrue(
                anchor["href"].startswith("tel:+19056338388"),
                f"menu order-styled CTA is not the restaurant phone: "
                f"{anchor['label']!r} -> {anchor['href']!r}",
            )

    def test_pr_safety_workflow_runs_the_python_suite(self):
        workflow = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("python3 -m unittest discover -s tests -v", workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("git diff --check", workflow)
        self.assertNotIn("issues: write", workflow)

    def test_homepage_does_not_load_menu_runtime(self):
        self.assertNotIn("js/menu-data.js", HTML)
        self.assertNotIn("js/menu.js", HTML)
        self.assertEqual(re.findall(r'<script[^>]+src="([^"]+)"', HTML), ["js/site.js"])

    def test_catering_cta_stays_phone_only(self):
        parser = LinkParser()
        parser.feed(HTML)
        catering = [
            a
            for a in parser.anchors
            if "catering" in a["label"].lower() or a["href"].endswith("#catering")
        ]
        self.assertGreaterEqual(len(catering), 1)
        for anchor in catering:
            if anchor["href"].endswith("#catering"):
                continue
            self.assertTrue(
                anchor["href"].startswith("tel:+19056338388"),
                f"catering CTA is not the restaurant phone: "
                f"{anchor['label']!r} -> {anchor['href']!r}",
            )

    def test_reveal_transition_delay_is_capped(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("Math.min(group, 6)", site_js)
        self.assertIn("prefers-reduced-motion: reduce", site_js)
        self.assertNotIn("Math.min(group, 12)", site_js)

    def test_json_ld_public_contact_matches_visible_facts(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        payload = json.loads(match.group(1))
        self.assertEqual(payload["telephone"], "+19056338388")
        self.assertIn("tel:+19056338388", HTML)
        self.assertEqual(
            payload["address"]["streetAddress"],
            "2405 Fairview St, Unit 3",
        )
        self.assertIn("2405 Fairview St, Unit 3", HTML)
        self.assertTrue(str(payload["hasMenu"]).endswith("menu.html"))
        self.assertIn("menu.html", HTML)

    def test_json_ld_hours_match_visible_schedule(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        by_day = {}
        for spec in payload["openingHoursSpecification"]:
            days = spec["dayOfWeek"]
            if isinstance(days, str):
                days = [days]
            for day in days:
                by_day[day] = (spec["opens"], spec["closes"])
        self.assertNotIn("Monday", by_day)
        self.assertEqual(by_day["Tuesday"], ("11:00", "21:00"))
        self.assertEqual(by_day["Wednesday"], ("11:00", "21:00"))
        self.assertEqual(by_day["Thursday"], ("11:00", "21:00"))
        self.assertEqual(by_day["Sunday"], ("11:00", "21:00"))
        self.assertEqual(by_day["Friday"], ("11:00", "22:00"))
        self.assertEqual(by_day["Saturday"], ("11:00", "22:00"))
        self.assertIn("Tue–Thu 11am–9pm", HTML)
        self.assertIn("Fri–Sat 11am–10pm", HTML)
        self.assertIn("Sun 11am–9pm", HTML)

    def test_deploy_config_has_no_order_redirects(self):
        self.assertNotIn("redirects", VERCEL)
        self.assertNotIn("rewrites", VERCEL)
        blob = json.dumps(VERCEL).lower()
        for banned in (
            "stripe",
            "clover",
            "doordash",
            "ubereats",
            "skipthedishes",
            "checkout",
        ):
            self.assertNotIn(banned, blob, banned)

    def test_new_windows_use_noopener(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        found_blank = 0
        for name, html in pages.items():
            self.assertIsNone(
                re.search(r"\son[a-z]+\s*=", html, re.I),
                f"{name} has an inline event handler",
            )
            for tag in re.findall(r"<a\b[^>]*>", html, re.I):
                self.assertNotIn("javascript:", tag.lower())
                if re.search(r'target\s*=\s*["\']_blank["\']', tag, re.I):
                    found_blank += 1
                    rel = re.search(r'rel\s*=\s*["\']([^"\']+)["\']', tag, re.I)
                    self.assertIsNotNone(rel, f"{name} blank target missing rel: {tag}")
                    self.assertIn("noopener", rel.group(1).split(), tag)
        self.assertGreaterEqual(found_blank, 8)

    def test_watchdog_observes_github_pages_landing(self):
        self.assertIn(
            'SITE="https://skywalker8888.github.io/dear-saigon-landing/"',
            WATCHDOG,
        )
        self.assertIsNone(
            re.search(
                r'SITE="https?://[^"]*(stripe|clover|doordash|ubereats|skipthedishes)',
                WATCHDOG,
                re.I,
            )
        )

    def test_runtime_js_has_no_network_or_storage_side_channels(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        menu_js = (ROOT / "js" / "menu.js").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", site_js)
        for blob in (site_js, menu_js):
            for banned in (
                "fetch(",
                "XMLHttpRequest",
                "WebSocket",
                "navigator.sendBeacon",
                "document.cookie",
                "localStorage",
                "sessionStorage",
                "eval(",
                "new Function",
            ):
                self.assertNotIn(banned, blob, banned)

    def test_responsive_image_candidates_exist(self):
        for source in re.findall(r'\bsrcset="([^"]+)"', HTML):
            for candidate in source.split(","):
                path = candidate.strip().split()[0]
                if path.startswith(("http://", "https://", "data:")):
                    continue
                self.assertTrue((ROOT / path).is_file(), f"missing srcset image: {path}")

    def test_all_tel_links_are_the_restaurant_number(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        total = 0
        for name, html in pages.items():
            hrefs = re.findall(r'href="(tel:[^"]+)"', html)
            self.assertGreaterEqual(len(hrefs), 1, name)
            total += len(hrefs)
            for href in hrefs:
                self.assertEqual(
                    href,
                    "tel:+19056338388",
                    f"{name} publishes a different phone destination: {href!r}",
                )
        self.assertGreaterEqual(total, 10)

    def test_json_ld_omits_ratings_reviews_and_offers(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        self.assertEqual(payload["@type"], "Restaurant")
        for banned in (
            "aggregateRating",
            "review",
            "reviews",
            "offers",
            "hasOfferCatalog",
            "potentialAction",
            "paymentAccepted",
            "starRating",
        ):
            self.assertNotIn(banned, payload, banned)
        self.assertTrue(
            payload["url"].startswith(
                "https://skywalker8888.github.io/dear-saigon-landing/"
            )
        )
        self.assertTrue(
            payload["hasMenu"].startswith(
                "https://skywalker8888.github.io/dear-saigon-landing/"
            )
        )
        self.assertTrue(
            payload["image"].startswith(
                "https://skywalker8888.github.io/dear-saigon-landing/assets/"
            )
        )
        self.assertEqual(payload["address"]["postalCode"], "L7R 2E4")
        self.assertEqual(payload["address"]["addressCountry"], "CA")

    def test_public_canonical_urls_stay_on_github_pages(self):
        pages = {
            "index.html": (
                HTML,
                "https://skywalker8888.github.io/dear-saigon-landing/",
            ),
            "menu.html": (
                (ROOT / "menu.html").read_text(encoding="utf-8"),
                "https://skywalker8888.github.io/dear-saigon-landing/menu.html",
            ),
        }
        for name, (html, expected) in pages.items():
            canonical = re.search(r'<link rel="canonical" href="([^"]+)"', html)
            og_url = re.search(r'<meta property="og:url" content="([^"]+)"', html)
            self.assertIsNotNone(canonical, name)
            self.assertIsNotNone(og_url, name)
            self.assertEqual(canonical.group(1), expected, name)
            self.assertEqual(og_url.group(1), expected, name)
            for url in (canonical.group(1), og_url.group(1)):
                for banned in (
                    "stripe",
                    "clover",
                    "doordash",
                    "ubereats",
                    "skipthedishes",
                    "checkout",
                ):
                    self.assertNotIn(banned, url.lower(), banned)

    def test_public_pages_have_no_embedded_browsing_surfaces(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            lower = html.lower()
            for tag in ("<iframe", "<object", "<embed", "<applet"):
                self.assertNotIn(tag, lower, f"{name} embeds {tag}")
            self.assertNotIn("navigator.serviceworker", lower, name)
            self.assertNotIn("manifest.json", lower, name)
            for tracker in (
                "gtag(",
                "googletagmanager",
                "facebook.net",
                "cdn.posthog",
                "assets.emergent.sh",
            ):
                self.assertNotIn(tracker, lower, f"{name} loads {tracker}")

    def test_og_images_exist_locally(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
        }
        prefix = "https://skywalker8888.github.io/dear-saigon-landing/"
        found = 0
        for name, html in pages.items():
            urls = re.findall(
                r'<meta (?:property|name)="(?:og:image|twitter:image)" content="([^"]+)"',
                html,
            )
            self.assertGreaterEqual(len(urls), 1, name)
            for url in urls:
                found += 1
                self.assertTrue(url.startswith(prefix), f"{name} og image: {url}")
                local = url[len(prefix) :]
                self.assertTrue(
                    (ROOT / local).is_file(),
                    f"{name} og image missing on disk: {local}",
                )
        self.assertGreaterEqual(found, 3)

    def test_json_ld_identity_stays_burlington_vietnamese(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        self.assertEqual(payload["@context"], "https://schema.org")
        self.assertEqual(payload["servesCuisine"], "Vietnamese")
        self.assertEqual(payload["address"]["@type"], "PostalAddress")
        self.assertEqual(payload["address"]["addressLocality"], "Burlington")
        self.assertEqual(payload["address"]["addressRegion"], "ON")
        for banned in ("sameAs", "email", "geo", "menu", "hasMap"):
            self.assertNotIn(banned, payload, banned)

    def test_pages_have_no_hijack_protocols_or_base_redirect(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            lower = html.lower()
            self.assertNotIn("<base", lower, name)
            self.assertNotIn('http-equiv="refresh"', lower, name)
            for protocol in ("mailto:", "sms:", "whatsapp:", "intent:", "ftp://"):
                self.assertNotIn(protocol, lower, f"{name} uses {protocol}")
            self.assertIsNone(
                re.search(r"""href=[\"']http://""", html, re.I),
                f"{name} has a plaintext http link",
            )

    def test_deploy_config_is_headers_only(self):
        self.assertEqual(list(VERCEL.keys()), ["headers"])
        self.assertEqual(len(VERCEL["headers"]), 1)
        self.assertEqual(VERCEL["headers"][0]["source"], "/(.*)")
        blob = json.dumps(VERCEL).lower()
        for banned in ("functions", "crons", "env", "builds", "routes"):
            self.assertNotIn(banned, blob, banned)

    def test_csp_blocks_remote_scripts_images_and_eval(self):
        csp = re.search(
            r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"',
            HTML,
        )
        self.assertIsNotNone(csp)
        policy = csp.group(1)
        self.assertIn("img-src 'self' data:", policy)
        self.assertNotIn("unsafe-eval", policy)
        self.assertNotIn("cdn.jsdelivr", policy.lower())
        self.assertNotIn("unpkg.com", policy.lower())
        script_src = re.search(r"script-src\s+([^;]+)", policy)
        self.assertIsNotNone(script_src)
        self.assertEqual(script_src.group(1).strip(), "'self'")
        img_src = re.search(r"img-src\s+([^;]+)", policy)
        self.assertNotIn("https:", img_src.group(1))
        self.assertNotIn("http:", img_src.group(1))

    def test_watchdog_fetch_is_read_only_pages_get(self):
        self.assertIn("contents: read", WATCHDOG)
        self.assertNotIn("contents: write", WATCHDOG)
        self.assertNotIn("pull-requests: write", WATCHDOG)
        self.assertIn('curl -s -o /tmp/p.html -w "%{http_code}" -L "$SITE"', WATCHDOG)
        self.assertNotIn("-X POST", WATCHDOG)
        self.assertNotIn("-X PUT", WATCHDOG)
        self.assertNotIn("--data", WATCHDOG)
        self.assertNotIn("https://$DOMAIN", WATCHDOG)
        self.assertNotIn("http://$DOMAIN", WATCHDOG)
        self.assertIn("socket.gethostbyname('$DOMAIN')", WATCHDOG)

    def test_runtime_js_does_not_navigate_or_open_windows(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        menu_js = (ROOT / "js" / "menu.js").read_text(encoding="utf-8")
        self.assertIn("location.hash", menu_js)
        for blob in (site_js, menu_js):
            for banned in (
                "location.href",
                "location.assign",
                "location.replace",
                "location.reload",
                "window.open",
                "document.location",
                "history.pushState",
                "history.replaceState",
            ):
                self.assertNotIn(banned, blob, banned)

    def test_public_pages_do_not_load_speed_insights(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            blob = html.lower()
            for banned in (
                "/_vercel/speed-insights",
                "window.si",
                "window.siq",
                "@vercel/speed-insights",
                "va.vercel-scripts.com",
            ):
                self.assertNotIn(banned, blob, f"{name} loads {banned}")

    def test_watchdog_does_not_checkout_or_mutate_git(self):
        self.assertNotIn("actions/checkout", WATCHDOG)
        self.assertNotIn("git push", WATCHDOG)
        self.assertNotIn("git commit", WATCHDOG)
        self.assertNotIn("git config", WATCHDOG)
        self.assertNotIn("gh pr ", WATCHDOG)
        self.assertNotIn("gh repo", WATCHDOG)
        self.assertIn("gh issue list", WATCHDOG)
        self.assertIn("gh issue comment", WATCHDOG)
        self.assertIn("gh issue create", WATCHDOG)
        self.assertIn("issues: write", WATCHDOG)

    def test_no_package_manifest_or_serverless_config(self):
        for name in (
            "package.json",
            "package-lock.json",
            "netlify.toml",
            "wrangler.toml",
            "firebase.json",
            "Dockerfile",
            "CNAME",
            "amplify.yml",
            "_redirects",
            "robots.txt",
        ):
            self.assertFalse(
                (ROOT / name).exists(),
                f"{name} would add a deploy or package surface",
            )

    def test_remote_resource_hints_are_google_fonts_only(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        allowed_preconnect = {
            "https://fonts.googleapis.com",
            "https://fonts.gstatic.com",
        }
        for name, html in pages.items():
            for tag in re.findall(r"<link\b[^>]*>", html, re.I):
                href_match = re.search(r'href="([^"]+)"', tag)
                self.assertIsNotNone(href_match, tag)
                href = href_match.group(1)
                lower = tag.lower()
                if "preconnect" in lower:
                    self.assertIn(href, allowed_preconnect, f"{name} preconnect {href}")
                if "stylesheet" in lower:
                    self.assertTrue(
                        href == "css/site.css"
                        or href.startswith("https://fonts.googleapis.com/css2?"),
                        f"{name} stylesheet {href}",
                    )
        self.assertNotIn("url(http", CSS.lower())
        self.assertNotIn("url(https", CSS.lower())
        self.assertNotIn("@import", CSS.lower())

    def test_runtime_js_has_no_workers_or_dynamic_imports(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        menu_js = (ROOT / "js" / "menu.js").read_text(encoding="utf-8")
        data_js = (ROOT / "js" / "menu-data.js").read_text(encoding="utf-8")
        for blob in (site_js, menu_js, data_js):
            for banned in (
                "Worker(",
                "SharedWorker",
                "ServiceWorker",
                "importScripts",
                "postMessage",
                "import(",
                "indexedDB",
                "caches.open",
                "navigator.geolocation",
            ):
                self.assertNotIn(banned, blob, banned)

    def test_json_ld_serialized_omits_commerce_actions(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        blob = json.dumps(payload).lower()
        for banned in (
            "orderaction",
            "reserveaction",
            "buyaction",
            "payaction",
            "quoteaction",
            "rsvpaction",
            "entrypoint",
            "targeturl",
        ):
            self.assertNotIn(banned, blob, banned)

    def test_workflows_never_use_pull_request_target(self):
        workflow_dir = ROOT / ".github" / "workflows"
        files = sorted(
            list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))
        )
        self.assertGreaterEqual(len(files), 2)
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("pull_request_target", text, path.name)
            self.assertNotIn("permissions: write-all", text, path.name)

    def test_ci_does_not_install_packages_or_third_party_actions(self):
        workflow_dir = ROOT / ".github" / "workflows"
        files = sorted(
            list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))
        )
        uses = []
        for path in files:
            text = path.read_text(encoding="utf-8")
            uses.extend(re.findall(r"^\s+uses:\s*(\S+)", text, re.M))
            lower = text.lower()
            for banned in (
                "npm ",
                "npx ",
                "yarn ",
                "pnpm ",
                "pip install",
                "pip3 install",
                "gem install",
                "composer ",
            ):
                self.assertNotIn(banned, lower, f"{path.name} {banned}")
        self.assertEqual(uses, ["actions/checkout@v7"])

    def test_csp_style_and_font_sources_are_pinned(self):
        csp = re.search(
            r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"',
            HTML,
        )
        self.assertIsNotNone(csp)
        policy = csp.group(1)
        style_src = re.search(r"style-src\s+([^;]+)", policy)
        self.assertIsNotNone(style_src)
        self.assertEqual(
            style_src.group(1).strip(),
            "'self' 'unsafe-inline' https://fonts.googleapis.com",
        )
        font_src = re.search(r"font-src\s+([^;]+)", policy)
        self.assertIsNotNone(font_src)
        self.assertEqual(
            font_src.group(1).strip(),
            "'self' https://fonts.gstatic.com",
        )
        lower = policy.lower()
        self.assertNotIn("https://cdn.", lower)
        self.assertNotIn("https://unpkg", lower)

    def test_json_ld_is_a_single_restaurant_document(self):
        blocks = re.findall(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        self.assertEqual(len(blocks), 1)
        payload = json.loads(blocks[0])
        self.assertIsInstance(payload["@type"], str)
        self.assertEqual(payload["@type"], "Restaurant")
        self.assertNotIn("@graph", payload)
        self.assertNotIn("@id", payload)
        blob = json.dumps(payload)
        for banned in (
            "FoodEstablishmentReservation",
            "MenuItem",
            "Offer",
            "Product",
            "DeliveryEvent",
            "Order",
        ):
            self.assertNotIn(banned, blob, banned)

    def test_open_graph_is_not_a_product_or_offer(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
        }
        allowed = {"restaurant.restaurant", "website"}
        for name, html in pages.items():
            types = re.findall(
                r'<meta property="og:type" content="([^"]+)"',
                html,
            )
            self.assertGreaterEqual(len(types), 1, name)
            for og_type in types:
                self.assertIn(og_type, allowed, f"{name} og:type {og_type}")
            lower = html.lower()
            for banned in (
                'og:type" content="product',
                'og:type" content="og:product',
                "product:price",
                "og:price",
                "twitter:label",
                "twitter:data",
                "product:availability",
            ):
                self.assertNotIn(banned, lower, f"{name} {banned}")

    def test_public_markup_has_no_protocol_relative_urls(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            self.assertIsNone(
                re.search(
                    r"""(?:src|href|content|action)\s*=\s*["']//""",
                    html,
                    re.I,
                ),
                f"{name} has a protocol-relative URL",
            )
            for value in re.findall(r'(?:src|href)="([^"]+)"', html, re.I):
                self.assertFalse(
                    value.startswith("//") or value.startswith("\\"),
                    f"{name} src/href starts with // or \\: {value!r}",
                )

    def test_vercel_cors_is_not_credentialed(self):
        header_map = {
            item["key"]: item["value"]
            for item in VERCEL["headers"][0]["headers"]
        }
        keys_lower = {key.lower() for key in header_map}
        for banned in (
            "access-control-allow-credentials",
            "access-control-allow-methods",
            "access-control-allow-headers",
        ):
            self.assertNotIn(banned, keys_lower, banned)
        origin_keys = [
            key
            for key in header_map
            if key.lower() == "access-control-allow-origin"
        ]
        self.assertEqual(len(origin_keys), 1)
        origin = header_map[origin_keys[0]]
        self.assertEqual(origin, "https://dearsaigon.com")
        self.assertNotEqual(origin, "*")
        blob = json.dumps(VERCEL).lower()
        self.assertNotIn('"*"', blob)

    def test_public_link_rels_are_allowlisted(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        allowed = {"icon", "canonical", "preconnect", "stylesheet"}
        found = set()
        for name, html in pages.items():
            for tag in re.findall(r"<link\b[^>]*>", html, re.I):
                rel = re.search(r'\brel="([^"]+)"', tag, re.I)
                self.assertIsNotNone(rel, tag)
                tokens = {part.lower() for part in rel.group(1).split()}
                self.assertTrue(
                    tokens <= allowed,
                    f"{name} link rel {sorted(tokens)} is not allowlisted: {tag}",
                )
                found |= tokens
                lower = tag.lower()
                for banned in (
                    "dns-prefetch",
                    "prefetch",
                    "preload",
                    "prerender",
                    "modulepreload",
                    "speculationrules",
                    "importmap",
                    "manifest",
                    "apple-touch-icon",
                    "alternate",
                ):
                    self.assertNotIn(banned, lower, f"{name} {banned}")
        self.assertTrue({"icon", "preconnect", "stylesheet"} <= found)

    def test_watchdog_token_is_not_sent_on_http(self):
        self.assertIn("GH_TOKEN: ${{ github.token }}", WATCHDOG)
        curl_lines = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bcurl\b", line)
        ]
        self.assertEqual(len(curl_lines), 1)
        curl = curl_lines[0]
        self.assertIn('"$SITE"', curl)
        for banned in (
            "GH_TOKEN",
            "github.token",
            "Authorization",
            "api.github.com",
            "-H",
            "--header",
            "-u ",
            "--user",
        ):
            self.assertNotIn(banned, curl, banned)
        self.assertNotIn("curl", WATCHDOG.split("gh issue list", 1)[1])

    def test_deploy_header_names_are_exactly_the_fail_closed_set(self):
        headers = VERCEL["headers"][0]["headers"]
        keys = [item["key"] for item in headers]
        self.assertEqual(
            keys,
            [
                "Access-Control-Allow-Origin",
                "X-Content-Type-Options",
                "Referrer-Policy",
                "X-Frame-Options",
                "Permissions-Policy",
            ],
        )
        header_map = {item["key"]: item["value"] for item in headers}
        self.assertEqual(
            header_map["Permissions-Policy"],
            "camera=(), microphone=(), geolocation=()",
        )
        policy = header_map["Permissions-Policy"].lower()
        for banned in ("payment", "interest-cohort", "*", "https:"):
            self.assertNotIn(banned, policy, banned)

    def test_runtime_js_has_no_payment_or_sensor_apis(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        menu_js = (ROOT / "js" / "menu.js").read_text(encoding="utf-8")
        data_js = (ROOT / "js" / "menu-data.js").read_text(encoding="utf-8")
        for blob in (site_js, menu_js, data_js):
            for banned in (
                "PaymentRequest",
                "ApplePaySession",
                "google.payments",
                "getUserMedia",
                "mediaDevices",
                "navigator.credentials",
                "navigator.bluetooth",
                "navigator.usb",
                "navigator.clipboard",
                "showDirectoryPicker",
                "requestMIDIAccess",
                "webkitRequestFileSystem",
            ):
                self.assertNotIn(banned, blob, banned)

    def test_public_pages_have_no_app_banners_or_pixels(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            lower = html.lower()
            for banned in (
                "apple-itunes-app",
                "google-play-app",
                "fb:app_id",
                "facebook-domain-verification",
                "google-site-verification",
                "hotjar",
                "cdn.segment.com",
                "js.sentry-cdn",
                "mixpanel",
                "clarity.ms",
                "googlesyndication",
                "doubleclick.net",
                "connect.facebook.net",
            ):
                self.assertNotIn(banned, lower, f"{name} {banned}")

    def test_json_ld_hasmenu_is_exactly_the_native_page(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        self.assertEqual(
            payload["hasMenu"],
            "https://skywalker8888.github.io/dear-saigon-landing/menu.html",
        )
        self.assertEqual(
            payload["url"],
            "https://skywalker8888.github.io/dear-saigon-landing/",
        )
        for banned in (
            "clover",
            "doordash",
            "ubereats",
            "skipthedishes",
            "stripe",
            "order",
            "checkout",
        ):
            self.assertNotIn(banned, payload["hasMenu"].lower(), banned)
            self.assertNotIn(banned, payload["url"].lower(), banned)

    def test_workflows_do_not_deploy_or_dispatch(self):
        workflow_dir = ROOT / ".github" / "workflows"
        files = sorted(
            list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))
        )
        self.assertGreaterEqual(len(files), 2)
        for path in files:
            text = path.read_text(encoding="utf-8")
            lower = text.lower()
            for banned in (
                "repository_dispatch",
                "workflow_run",
                "deployment:",
                "environment:",
                "vercel deploy",
                "gh release",
                "peaceiris/actions-gh-pages",
                "jamesives/github-pages-deploy-action",
            ):
                self.assertNotIn(banned, lower, f"{path.name} {banned}")
            self.assertNotIn("\n  push:", text, path.name)
            self.assertNotIn("\n  release:", text, path.name)

    def test_csp_has_no_report_collector(self):
        csp = re.search(
            r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"',
            HTML,
        )
        self.assertIsNotNone(csp)
        policy = csp.group(1).lower()
        self.assertIn("connect-src 'none'", policy)
        for banned in (
            "report-uri",
            "report-to",
            "connect-src *",
            "connect-src https:",
            "connect-src http:",
            "script-src-elem",
            "strict-dynamic",
        ):
            self.assertNotIn(banned, policy, banned)

    def test_hours_status_is_written_with_textcontent(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("t.textContent = s.text", site_js)
        self.assertIn('el.querySelector(".status-text")', site_js)
        self.assertNotIn("t.innerHTML", site_js)
        self.assertNotIn("el.innerHTML", site_js)
        self.assertNotIn("innerHTML = s.text", site_js)
        self.assertNotIn("insertAdjacentHTML", site_js)
        self.assertNotIn("outerHTML", site_js)

    def test_json_ld_keys_are_exactly_the_public_fact_set(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        self.assertEqual(
            set(payload),
            {
                "@context",
                "@type",
                "name",
                "image",
                "servesCuisine",
                "telephone",
                "address",
                "url",
                "hasMenu",
                "openingHoursSpecification",
            },
        )
        self.assertEqual(
            set(payload["address"]),
            {
                "@type",
                "streetAddress",
                "addressLocality",
                "addressRegion",
                "postalCode",
                "addressCountry",
            },
        )

    def test_workflow_files_are_exactly_the_fail_closed_set(self):
        workflow_dir = ROOT / ".github" / "workflows"
        names = sorted(path.name for path in workflow_dir.iterdir() if path.is_file())
        self.assertEqual(names, ["pr-safety.yml", "watchdog.yml"])
        for extra in (
            "deploy.yml",
            "pages.yml",
            "release.yml",
            "publish.yml",
            "vercel.yml",
        ):
            self.assertFalse((workflow_dir / extra).exists(), extra)

    def test_css_has_no_script_or_binding_sinks(self):
        lower = CSS.lower()
        for banned in (
            "javascript:",
            "expression(",
            "behavior:url",
            "behavior: url",
            "-moz-binding",
            "url(data:",
            "url(https:",
            "url(http:",
            "url(//",
            "@import",
        ):
            self.assertNotIn(banned, lower, banned)

    def test_http_equiv_is_csp_only(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            equivs = [
                value.lower()
                for value in re.findall(
                    r'http-equiv=["\']([^"\']+)["\']', html, re.I
                )
            ]
            if name == "index.html":
                self.assertEqual(equivs, ["content-security-policy"])
            else:
                self.assertEqual(equivs, [], name)
            for banned in (
                "refresh",
                "set-cookie",
                "x-ua-compatible",
                "pragma",
                "window-target",
                "content-type",
            ):
                self.assertNotIn(banned, equivs, f"{name} http-equiv {banned}")

    def test_csp_does_not_widen_frame_worker_or_media(self):
        csp = re.search(
            r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"',
            HTML,
        )
        self.assertIsNotNone(csp)
        policy = csp.group(1).lower()
        self.assertIn("default-src 'self'", policy)
        self.assertIn("object-src 'none'", policy)
        for banned in (
            "frame-src *",
            "frame-src https:",
            "frame-src http:",
            "worker-src *",
            "worker-src https:",
            "child-src *",
            "media-src *",
            "media-src https:",
            "manifest-src",
            "prefetch-src",
            "blob:",
            "filesystem:",
        ):
            self.assertNotIn(banned, policy, banned)

    def test_csp_policy_is_exactly_the_fail_closed_string(self):
        csp = re.search(
            r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"',
            HTML,
        )
        self.assertIsNotNone(csp)
        self.assertEqual(
            csp.group(1),
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; script-src 'self'; connect-src 'none'; font-src 'self' https://fonts.gstatic.com; object-src 'none'; base-uri 'self'; form-action 'none'",
        )
        self.assertEqual(HTML.count("Content-Security-Policy"), 1)
        self.assertNotIn("Content-Security-Policy-Report-Only", HTML)

    def test_workflow_permissions_are_exactly_the_fail_closed_maps(self):
        def permission_map(text):
            match = re.search(
                r"^permissions:\n((?:[ \t]+\S+:[ \t]+\S+\n)+)",
                text,
                re.M,
            )
            self.assertIsNotNone(match)
            return dict(re.findall(r"^\s+(\S+):\s+(\S+)\s*$", match.group(1), re.M))

        pr_safety = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertEqual(permission_map(pr_safety), {"contents": "read"})
        self.assertEqual(
            permission_map(WATCHDOG),
            {"issues": "write", "contents": "read"},
        )
        for text in (pr_safety, WATCHDOG):
            for banned in (
                "id-token:",
                "actions: write",
                "packages: write",
                "contents: write",
                "pull-requests:",
                "deployments:",
                "security-events:",
            ):
                self.assertNotIn(banned, text, banned)

    def test_workflow_triggers_are_exactly_the_fail_closed_set(self):
        def on_keys(text):
            match = re.search(
                r"^on:\n((?:[ \t].+\n)+)",
                text,
                re.M,
            )
            self.assertIsNotNone(match)
            return re.findall(r"^  ([A-Za-z0-9_-]+):", match.group(1), re.M)

        pr_safety = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertEqual(on_keys(pr_safety), ["pull_request", "workflow_dispatch"])
        self.assertEqual(on_keys(WATCHDOG), ["schedule", "workflow_dispatch"])
        for text in (pr_safety, WATCHDOG):
            for banned in (
                "push:",
                "pull_request_target",
                "issue_comment:",
                "workflow_run:",
                "release:",
                "repository_dispatch:",
                "discussion:",
            ):
                self.assertNotIn(banned, text, banned)

    def test_json_ld_hours_spec_keys_are_exact(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        specs = payload["openingHoursSpecification"]
        self.assertEqual(len(specs), 2)
        allowed = {"@type", "dayOfWeek", "opens", "closes"}
        for spec in specs:
            self.assertEqual(set(spec), allowed, spec)
            self.assertEqual(spec["@type"], "OpeningHoursSpecification")
            self.assertRegex(spec["opens"], r"^\d{2}:\d{2}$")
            self.assertRegex(spec["closes"], r"^\d{2}:\d{2}$")
            for banned in (
                "validFrom",
                "validThrough",
                "url",
                "description",
                "hoursAvailable",
            ):
                self.assertNotIn(banned, spec, banned)

    def test_public_html_files_are_exactly_the_known_set(self):
        names = sorted(path.name for path in ROOT.glob("*.html"))
        self.assertEqual(names, ["index.html", "menu.html", "phone-ai.html"])
        for extra in (
            "order.html",
            "checkout.html",
            "cart.html",
            "pay.html",
            "reservations.html",
        ):
            self.assertFalse((ROOT / extra).exists(), extra)

    def test_runtime_js_files_are_exactly_the_known_set(self):
        js_dir = ROOT / "js"
        names = sorted(path.name for path in js_dir.glob("*.js"))
        self.assertEqual(names, ["menu-data.js", "menu.js", "site.js"])
        for extra in (
            "analytics.js",
            "checkout.js",
            "hours.js",
            "vendor.js",
        ):
            self.assertFalse((js_dir / extra).exists(), extra)

    def test_script_tags_are_json_ld_or_local_src_only(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        expected_src = {
            "index.html": ["js/site.js"],
            "menu.html": ["js/menu-data.js", "js/menu.js", "js/site.js"],
            "phone-ai.html": [],
        }
        for name, html in pages.items():
            tags = re.findall(r"<script\b([^>]*)>", html, re.I)
            srcs = []
            inline_count = 0
            for attrs in tags:
                src = re.search(r'\bsrc="([^"]+)"', attrs, re.I)
                script_type = re.search(r'\btype="([^"]+)"', attrs, re.I)
                if src:
                    srcs.append(src.group(1))
                    self.assertTrue(
                        src.group(1).startswith("js/") and src.group(1).endswith(".js"),
                        f"{name} script src {src.group(1)!r}",
                    )
                    continue
                inline_count += 1
                if name == "index.html":
                    self.assertEqual(script_type.group(1), "application/ld+json")
                else:
                    self.assertTrue(
                        script_type is None
                        or script_type.group(1).lower()
                        in {"text/javascript", "application/javascript"},
                        f"{name} unexpected inline script type {attrs!r}",
                    )
            self.assertEqual(srcs, expected_src[name], name)
            if name == "menu.html":
                self.assertEqual(inline_count, 0, name)
            else:
                self.assertEqual(inline_count, 1, name)

    def test_concept_inline_script_has_no_network_or_dom_sinks(self):
        phone = (ROOT / "phone-ai.html").read_text(encoding="utf-8")
        blocks = re.findall(
            r"<script\b([^>]*)>(.*?)</script>",
            phone,
            re.I | re.S,
        )
        self.assertEqual(len(blocks), 1)
        attrs, body = blocks[0]
        self.assertNotIn("src=", attrs.lower())
        self.assertIn("IntersectionObserver", body)
        self.assertIn("prefers-reduced-motion", body)
        for banned in (
            "fetch(",
            "XMLHttpRequest",
            "WebSocket",
            "eval(",
            "innerHTML",
            "document.write",
            "document.cookie",
            "localStorage",
            "sessionStorage",
            "location.href",
            "window.open",
            "Function(",
            "import(",
        ):
            self.assertNotIn(banned, body, banned)

    def test_watchdog_schedule_is_exactly_the_fail_closed_cron(self):
        crons = re.findall(r"cron:\s*'([^']+)'", WATCHDOG)
        self.assertEqual(crons, ["17 13 * * *"])
        self.assertNotIn("cron: '* * * * *'", WATCHDOG)
        self.assertNotIn('cron: "* * * * *"', WATCHDOG)
        self.assertEqual(WATCHDOG.count("cron:"), 1)
        for banned in (
            "push:",
            "pull_request:",
            "workflow_run:",
            "repository_dispatch:",
        ):
            self.assertNotIn(banned, WATCHDOG, banned)

    def test_watchdog_issue_identity_is_exact(self):
        self.assertIn('title="Dear Saigon watchdog: action needed"', WATCHDOG)
        self.assertIn('--search "in:title $title"', WATCHDOG)
        self.assertIn('gh issue list --repo "$GITHUB_REPOSITORY"', WATCHDOG)
        self.assertIn('gh issue create --repo "$GITHUB_REPOSITORY"', WATCHDOG)
        self.assertIn('gh issue comment "$existing" --repo "$GITHUB_REPOSITORY"', WATCHDOG)
        self.assertNotIn("--repo sky3388/", WATCHDOG)
        self.assertNotIn("gh issue delete", WATCHDOG)
        self.assertNotIn("gh issue edit", WATCHDOG)
        self.assertNotIn("gh issue close", WATCHDOG)

    def test_hours_clock_uses_toronto_not_local(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn('timeZone: "America/Toronto"', site_js)
        self.assertIn("hour12: false", site_js)
        self.assertIn("parseInt(map.hour, 10) % 24", site_js)
        self.assertIn("Intl.DateTimeFormat", site_js)
        for banned in (
            "getHours(",
            "getDay(",
            "getTimezoneOffset(",
            "toLocaleString(",
            "Date.now()",
        ):
            self.assertNotIn(banned, site_js, banned)
        self.assertEqual(site_js.count("America/Toronto"), 1)

    def test_hours_status_only_mutates_hours_pills(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertEqual(
            site_js.count('querySelectorAll("[data-hours-pill]")'),
            1,
        )
        self.assertIn(
            'el.classList.remove("is-open", "is-closed")',
            site_js,
        )
        self.assertIn(
            'el.classList.add(s.open ? "is-open" : "is-closed")',
            site_js,
        )
        self.assertNotIn("document.body.classList", site_js)
        self.assertNotIn("document.documentElement.classList", site_js)
        self.assertNotIn('querySelectorAll(".status-text")', site_js)
        self.assertNotIn('querySelectorAll("*")', site_js)

    def test_hours_poll_is_one_minute_not_a_busy_loop(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertEqual(site_js.count("setInterval("), 1)
        self.assertIn("setInterval(render, 60000)", site_js)
        self.assertNotIn("setInterval(render, 0)", site_js)
        self.assertNotIn("setInterval(render, 1000)", site_js)
        self.assertNotIn("requestAnimationFrame", site_js)
        self.assertNotIn("setTimeout(", site_js)
        self.assertNotIn("while (true)", site_js)

    def test_nav_toggle_only_flips_open_state(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn('document.querySelector(".topbar")', site_js)
        self.assertIn('document.querySelector(".nav-toggle")', site_js)
        self.assertIn("if (!bar || !btn) return", site_js)
        self.assertIn('bar.classList.toggle("is-open")', site_js)
        self.assertIn(
            'btn.setAttribute("aria-expanded", open ? "true" : "false")',
            site_js,
        )
        self.assertNotIn("bar.innerHTML", site_js)
        self.assertNotIn("btn.innerHTML", site_js)
        self.assertNotIn("location.href", site_js)
        self.assertNotIn("window.open", site_js)

    def test_pr_safety_pins_checkout_without_write_credentials(self):
        workflow = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("uses: actions/checkout@v7", workflow)
        self.assertIn("fetch-depth: 0", workflow)
        self.assertNotIn("persist-credentials: true", workflow)
        self.assertNotIn("token:", workflow)
        self.assertNotIn("ssh-key:", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("github.token", workflow)
        self.assertNotIn("permissions: write-all", workflow)
        self.assertEqual(
            re.findall(r"^\s+uses:\s*(\S+)", workflow, re.M),
            ["actions/checkout@v7"],
        )

    def test_css_files_are_exactly_the_known_set(self):
        css_dir = ROOT / "css"
        names = sorted(path.name for path in css_dir.glob("*.css"))
        self.assertEqual(names, ["site.css"])
        for extra in (
            "vendor.css",
            "analytics.css",
            "checkout.css",
            "theme.css",
        ):
            self.assertFalse((css_dir / extra).exists(), extra)

    def test_json_ld_address_region_and_country_are_exact(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        address = payload["address"]
        self.assertEqual(address["@type"], "PostalAddress")
        self.assertEqual(address["streetAddress"], "2405 Fairview St, Unit 3")
        self.assertEqual(address["addressLocality"], "Burlington")
        self.assertEqual(address["addressRegion"], "ON")
        self.assertEqual(address["postalCode"], "L7R 2E4")
        self.assertEqual(address["addressCountry"], "CA")
        self.assertNotEqual(address["addressLocality"], "Toronto")
        self.assertNotEqual(address["addressCountry"], "US")

    def test_watchdog_curl_only_fetches_github_pages_landing(self):
        curl_lines = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bcurl\b", line)
        ]
        self.assertEqual(len(curl_lines), 1)
        curl = curl_lines[0]
        self.assertIn('"$SITE"', curl)
        self.assertIn("-L", curl)
        self.assertIn("/tmp/p.html", curl)
        self.assertNotIn("$DOMAIN", curl)
        self.assertNotIn("dearsaigonburlington.com", curl)
        self.assertNotIn("https://dearsaigon.com", curl)
        self.assertNotIn("wget ", WATCHDOG)
        self.assertNotIn("nc ", WATCHDOG)
        self.assertNotIn("ssh ", WATCHDOG)

    def test_watchdog_issue_payload_is_site_and_alerts_only(self):
        self.assertIn(
            'body=$(printf "Automated check on %s\\n\\n%b\\nSite: %s" "$(date -u)" "$alerts" "$SITE")',
            WATCHDOG,
        )
        issue_block = WATCHDOG.split('if [ -n "$alerts" ]; then', 1)[1]
        self.assertNotIn("$GH_TOKEN", issue_block)
        self.assertNotIn("github.token", issue_block)
        self.assertNotIn("--body-file", issue_block)
        self.assertNotIn("cat <<", issue_block)
        self.assertIn('--body "$body"', issue_block)

    def test_ci_runs_on_github_hosted_ubuntu_only(self):
        workflow_dir = ROOT / ".github" / "workflows"
        files = sorted(
            list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))
        )
        self.assertEqual(
            [path.name for path in files],
            ["pr-safety.yml", "watchdog.yml"],
        )
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("runs-on:"), 1, path.name)
            self.assertIn("runs-on: ubuntu-latest", text)
            self.assertNotIn("self-hosted", text)
            self.assertNotIn("container:", text)
            self.assertNotIn("runs-on: windows", text)
            self.assertNotIn("runs-on: macos", text)

    def test_pr_safety_diff_check_compares_base_ref_to_head(self):
        workflow = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            'git diff --check "origin/${{ github.base_ref }}...HEAD"',
            workflow,
        )
        self.assertNotIn("git push", workflow)
        self.assertNotIn("git commit", workflow)
        self.assertNotIn("git rebase", workflow)
        self.assertNotIn("git merge", workflow)
        self.assertNotIn("git force", workflow)
        self.assertNotIn("GITHUB_TOKEN", workflow)

    def test_hours_open_windows_match_published_schedule(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("0: [11, 21]", site_js)
        self.assertIn("2: [11, 21]", site_js)
        self.assertIn("3: [11, 21]", site_js)
        self.assertIn("4: [11, 21]", site_js)
        self.assertIn("5: [11, 22]", site_js)
        self.assertIn("6: [11, 22]", site_js)
        self.assertNotIn("0: [11, 22]", site_js)
        self.assertNotIn("2: [11, 22]", site_js)
        self.assertNotIn("5: [11, 21]", site_js)
        self.assertNotIn("6: [11, 21]", site_js)

    def test_json_ld_image_is_the_local_hero_asset(self):
        match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            HTML,
            re.DOTALL,
        )
        payload = json.loads(match.group(1))
        self.assertEqual(
            payload["image"],
            "https://skywalker8888.github.io/dear-saigon-landing/assets/hero-platter-1200.jpg",
        )
        self.assertTrue((ROOT / "assets/hero-platter-1200.jpg").is_file())
        lower = payload["image"].lower()
        for banned in (
            "cloudinary",
            "imgur",
            "unsplash",
            "googleusercontent",
            "fbcdn",
        ):
            self.assertNotIn(banned, lower, banned)

    def test_concept_page_is_the_only_noindex_html(self):
        phone = (ROOT / "phone-ai.html").read_text(encoding="utf-8")
        menu = (ROOT / "menu.html").read_text(encoding="utf-8")
        self.assertIn('name="robots" content="noindex,nofollow"', phone)
        self.assertIn('name="robots" content="index,follow"', HTML)
        self.assertIn('name="robots" content="index,follow"', menu)
        self.assertNotIn("noindex", HTML.lower())
        self.assertNotIn("noindex", menu.lower())
        self.assertNotIn("index,follow", phone.lower())

    def test_reveal_observer_unobserves_after_reveal(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("new IntersectionObserver", site_js)
        self.assertIn("io.unobserve(el)", site_js)
        self.assertIn('el.classList.add("in")', site_js)
        self.assertIn("threshold: 0.14", site_js)
        self.assertIn('querySelectorAll(".reveal")', site_js)
        self.assertNotIn("io.observe(document)", site_js)
        self.assertNotIn('querySelectorAll("*")', site_js)

    def test_watchdog_missing_menu_link_does_not_open_an_issue(self):
        self.assertIn('if grep -q "menu.html" /tmp/p.html; then', WATCHDOG)
        self.assertIn("Homepage does not link to menu.html.", WATCHDOG)
        menu_block = WATCHDOG.split(
            "# 6) Native menu remains available from the homepage.", 1
        )[1].split("# Raise an issue", 1)[0]
        self.assertNotIn("alerts=", menu_block)
        alert_lines = [
            line for line in WATCHDOG.splitlines() if "alerts=" in line
        ]
        self.assertNotIn("menu.html", "\n".join(alert_lines))

    def test_watchdog_visit_only_wording_grep_is_exact(self):
        self.assertIn(
            'grep -Eqi "Checkout|Pay Now|ready in ~20 min|no app fees"',
            WATCHDOG,
        )
        self.assertIn(
            'grep -q "Online ordering is not enabled on this page."',
            WATCHDOG,
        )
        self.assertIn("Google listing links are allowed", WATCHDOG)
        self.assertNotIn('grep -Eqi "order"', WATCHDOG)
        self.assertNotIn('grep -Eqi "Order"', WATCHDOG)

    def test_watchdog_issue_list_is_open_state_only(self):
        self.assertIn(
            'existing=$(gh issue list --repo "$GITHUB_REPOSITORY" --state open --search "in:title $title"',
            WATCHDOG,
        )
        self.assertNotIn("--state all", WATCHDOG)
        self.assertNotIn("--state closed", WATCHDOG)
        self.assertNotIn("gh issue list --web", WATCHDOG)
        self.assertNotIn("gh issue list --json", WATCHDOG.split("--json number", 1)[0])

    def test_watchdog_issue_writes_fail_open(self):
        self.assertIn(
            'gh issue comment "$existing" --repo "$GITHUB_REPOSITORY" --body "$body" || true',
            WATCHDOG,
        )
        self.assertIn(
            'gh issue create --repo "$GITHUB_REPOSITORY" --title "$title" --body "$body" || true',
            WATCHDOG,
        )
        self.assertEqual(WATCHDOG.count("gh issue comment"), 1)
        self.assertEqual(WATCHDOG.count("gh issue create"), 1)

    def test_hours_weekday_map_is_sun_through_sat(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            "var wdMap = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };",
            site_js,
        )
        self.assertIn('weekday: "short"', site_js)
        self.assertIn("formatToParts(new Date())", site_js)
        self.assertNotIn("Sun: 1", site_js)
        self.assertNotIn("Mon: 0", site_js)
        self.assertNotIn("Sat: 0", site_js)

    def test_reveal_without_observer_still_shows_content(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            'if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches)',
            site_js,
        )
        self.assertIn(
            'els.forEach(function (e) { e.classList.add("in"); });',
            site_js,
        )
        self.assertIn(".reveal, .reveal.in { opacity: 1; transform: none; }", CSS)
        self.assertNotIn("els.forEach(function (e) { e.remove(); });", site_js)
        self.assertNotIn('e.style.display = "none"', site_js)
        self.assertNotIn("e.hidden = true", site_js)

    def test_site_js_listeners_are_nav_toggle_click_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        listeners = re.findall(r'\.addEventListener\("([^"]+)"', site_js)
        self.assertEqual(listeners, ["click"])
        self.assertIn('btn.addEventListener("click"', site_js)
        for banned in (
            'addEventListener("hashchange"',
            'addEventListener("message"',
            'addEventListener("storage"',
            'addEventListener("submit"',
            'addEventListener("load"',
        ):
            self.assertNotIn(banned, site_js, banned)

    def test_hours_open_interval_is_half_open(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            "now.minutes >= today[0] * 60 && now.minutes < today[1] * 60",
            site_js,
        )
        self.assertNotIn("now.minutes <= today[1] * 60", site_js)
        self.assertNotIn("now.minutes > today[1] * 60", site_js)

    def test_watchdog_up_check_requires_http_200_and_brand(self):
        self.assertIn(
            '[ "$code" = "200" ] && grep -q "DEAR SAIGON" /tmp/p.html',
            WATCHDOG,
        )
        self.assertEqual(WATCHDOG.count('[ "$code" = "200" ]'), 1)
        self.assertIn("Website DOWN or broken", WATCHDOG)
        self.assertNotIn('[ "$code" = "301" ]', WATCHDOG)
        self.assertNotIn('[ "$code" = "000" ]', WATCHDOG)

    def test_watchdog_dns_uses_socket_lookup_only(self):
        dns_block = WATCHDOG.split(
            "# 2) Observe custom-domain DNS", 1
        )[1].split("# 3)", 1)[0]
        self.assertIn(
            "python3 -c \"import socket,sys; socket.gethostbyname('$DOMAIN')\"",
            dns_block,
        )
        self.assertIn("This check does not authorize a Pages or DNS change.", dns_block)
        for banned in ("curl", "wget", "urllib", "requests", "http.client"):
            self.assertNotIn(banned, dns_block, banned)

    def test_hours_fmt_time_is_12_hour_with_am_pm(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn('var ampm = hour24 >= 12 ? "pm" : "am";', site_js)
        self.assertIn("var h = hour24 % 12; if (h === 0) h = 12;", site_js)
        self.assertIn("return h + ampm;", site_js)
        self.assertIn("fmtTime(today[0])", site_js)
        self.assertIn("fmtTime(today[1])", site_js)
        self.assertNotIn("toLocaleTimeString", site_js)
        self.assertNotIn("hour24 + \":00\"", site_js)
        self.assertNotIn("padStart", site_js)

    def test_hours_next_opening_skips_closed_days(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            'if (today && now.minutes < today[0] * 60) return "today " + fmtTime(today[0]);',
            site_js,
        )
        self.assertIn("for (var i = 1; i <= 7; i++) {", site_js)
        self.assertIn("var d = (now.day + i) % 7;", site_js)
        self.assertIn("if (HOURS[d]) {", site_js)
        self.assertIn('var label = i === 1 ? "tomorrow" : DAY_NAMES[d];', site_js)
        self.assertIn('return "soon";', site_js)
        self.assertNotIn("HOURS[now.day + 1]", site_js)
        self.assertNotIn("return DAY_NAMES[now.day]", site_js)

    def test_hours_near_close_copy_uses_sixty_minute_threshold(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("var minsLeft = today[1] * 60 - now.minutes;", site_js)
        self.assertIn(
            'if (minsLeft <= 60) return { open: true, text: "Open now · closes " + fmtTime(today[1]) };',
            site_js,
        )
        self.assertIn(
            'return { open: true, text: "Open now · until " + fmtTime(today[1]) };',
            site_js,
        )
        self.assertIn(
            'return { open: false, text: "Closed — opens " + nextOpening(now) };',
            site_js,
        )
        self.assertNotIn("minsLeft <= 0", site_js)
        self.assertNotIn("minsLeft < 60", site_js)
        self.assertNotIn("Order now", site_js)

    def test_hours_day_names_are_sun_through_sat(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            'var DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];',
            site_js,
        )
        self.assertLess(site_js.index("Sunday"), site_js.index("Monday"))
        self.assertNotIn('DAY_NAMES = ["Monday"', site_js)
        self.assertNotIn('"Mon"', site_js.split("var wdMap", 1)[0])
        self.assertNotIn("DAY_NAMES[now.day + i]", site_js)

    def test_toronto_minutes_use_hour_and_minute_parts(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            "minutes: (parseInt(map.hour, 10) % 24) * 60 + parseInt(map.minute, 10)",
            site_js,
        )
        self.assertIn('hour: "numeric"', site_js)
        self.assertIn('minute: "numeric"', site_js)
        self.assertNotIn("map.second", site_js)
        self.assertNotIn("getMinutes(", site_js)
        self.assertNotIn("getSeconds(", site_js)
        self.assertNotIn("* 3600", site_js)

    def test_watchdog_curl_failure_is_treated_as_down(self):
        self.assertIn(
            'code=$(curl -s -o /tmp/p.html -w "%{http_code}" -L "$SITE" || echo 000)',
            WATCHDOG,
        )
        self.assertIn("Website DOWN or broken (HTTP $code)", WATCHDOG)
        self.assertIn(
            'alerts="${alerts}- 🔴 Website is down or not rendering (HTTP $code).\\n"',
            WATCHDOG,
        )
        self.assertNotIn("|| echo 200", WATCHDOG)
        self.assertNotIn('[ "$code" != "000" ]', WATCHDOG)
        self.assertNotIn('[ -n "$code" ]', WATCHDOG)

    def test_watchdog_alerts_only_append_on_failing_checks(self):
        self.assertEqual(WATCHDOG.count("alerts="), 6)
        self.assertIn('alerts=""', WATCHDOG)
        appends = re.findall(r'alerts="\$\{alerts\}[^"]*"', WATCHDOG)
        self.assertEqual(
            appends,
            [
                'alerts="${alerts}- 🔴 Website is down or not rendering (HTTP $code).\\n"',
                'alerts="${alerts}- 🔴 Visit-only safety wording is missing or a transactional claim is present.\\n"',
                'alerts="${alerts}- 🔴 Visit-only safety statement is missing.\\n"',
                'alerts="${alerts}- 🔴 Third-party analytics or preview instrumentation detected.\\n"',
                'alerts="${alerts}- 🔴 Visit-only page contains a third-party order destination. Confirm before publishing.\\n"',
            ],
        )
        joined = "\n".join(appends)
        for banned in ("$DOMAIN", "menu.html", "DNS", "Pages"):
            self.assertNotIn(banned, joined, banned)

    def test_watchdog_note_only_writes_step_summary(self):
        self.assertIn(
            'note() { echo "- $1" >> "$GITHUB_STEP_SUMMARY"; }',
            WATCHDOG,
        )
        self.assertEqual(WATCHDOG.count("GITHUB_STEP_SUMMARY"), 2)
        self.assertNotIn("curl -X POST", WATCHDOG)
        self.assertNotIn("hooks.slack.com", WATCHDOG)
        self.assertNotIn("discord.com", WATCHDOG)
        self.assertNotIn("mailx", WATCHDOG)
        self.assertNotIn("sendmail", WATCHDOG)
        self.assertNotIn("ntfy", WATCHDOG)

    def test_hours_status_text_writes_only_when_node_exists(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("var t = el.querySelector(\".status-text\");", site_js)
        self.assertIn("if (t) t.textContent = s.text;", site_js)
        self.assertNotIn("t.innerHTML = s.text", site_js)
        self.assertNotIn("el.textContent = s.text", site_js)
        self.assertNotIn("el.innerHTML = s.text", site_js)
        self.assertNotIn("t.innerText = s.text", site_js)

    def test_hours_open_status_requires_a_todays_window(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            "if (today && now.minutes >= today[0] * 60 && now.minutes < today[1] * 60)",
            site_js,
        )
        self.assertNotIn(
            "if (now.minutes >= today[0] * 60 && now.minutes < today[1] * 60)",
            site_js,
        )
        self.assertNotIn("today || [11, 21]", site_js)
        self.assertNotIn("today[0] || 11", site_js)
        self.assertNotIn("HOURS[now.day] || HOURS[0]", site_js)

    def test_hours_render_runs_immediately_before_poll(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertEqual(site_js.count("render();"), 1)
        self.assertIn("render();\n  setInterval(render, 60000);", site_js)
        self.assertNotIn("setInterval(render, 60000);\n  render();", site_js)
        self.assertNotIn("setTimeout(render", site_js)
        self.assertNotIn("requestIdleCallback", site_js)

    def test_reveal_skips_non_intersecting_entries(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("if (!entry.isIntersecting) return;", site_js)
        self.assertIn("var el = entry.target;", site_js)
        self.assertIn("io.unobserve(el);", site_js)
        self.assertNotIn("entry.intersectionRatio > 0", site_js)
        self.assertNotIn("io.disconnect()", site_js)
        self.assertNotIn("el.remove()", site_js)

    def test_hours_clock_maps_en_us_format_parts(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn('new Intl.DateTimeFormat("en-US"', site_js)
        self.assertIn(
            "parts.forEach(function (p) { map[p.type] = p.value; });",
            site_js,
        )
        self.assertIn("day: wdMap[map.weekday]", site_js)
        self.assertNotIn('DateTimeFormat("en-CA"', site_js)
        self.assertNotIn("format(new Date())", site_js)
        self.assertNotIn("toLocaleDateString", site_js)
        self.assertNotIn("map[p.value]", site_js)

    def test_watchdog_visit_only_check_is_if_elif_else(self):
        self.assertIn(
            'if grep -Eqi "Checkout|Pay Now|ready in ~20 min|no app fees" /tmp/p.html; then',
            WATCHDOG,
        )
        self.assertIn(
            'elif grep -q "Online ordering is not enabled on this page." /tmp/p.html; then',
            WATCHDOG,
        )
        txn = WATCHDOG.index(
            'if grep -Eqi "Checkout|Pay Now|ready in ~20 min|no app fees" /tmp/p.html; then'
        )
        safety = WATCHDOG.index(
            'elif grep -q "Online ordering is not enabled on this page." /tmp/p.html; then'
        )
        missing = WATCHDOG.index("Visit-only safety statement is missing.")
        self.assertLess(txn, safety)
        self.assertLess(safety, missing)
        self.assertEqual(
            re.findall(
                r'^\s*if grep -q "Online ordering is not enabled on this page\."',
                WATCHDOG,
                re.M,
            ),
            [],
        )
        self.assertNotIn('grep -Eqi "order online"', WATCHDOG)

    def test_reveal_stagger_uses_parent_index_and_capped_step(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            "var group = el.parentElement ? Array.prototype.indexOf.call(el.parentElement.children, el) : 0;",
            site_js,
        )
        self.assertIn(
            'el.style.transitionDelay = Math.min(group, 6) * 70 + "ms";',
            site_js,
        )
        self.assertNotIn("el.parentElement.children.length", site_js)
        self.assertNotIn("* 1000", site_js)
        self.assertNotIn("Math.min(group, 12)", site_js)
        self.assertNotIn("transitionDelay = group", site_js)

    def test_reveal_observer_root_margin_does_not_prefetch(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            '{ threshold: 0.14, rootMargin: "0px 0px -8% 0px" }',
            site_js,
        )
        self.assertIn(
            "els.forEach(function (e) { io.observe(e); });",
            site_js,
        )
        self.assertNotIn('rootMargin: "1000px"', site_js)
        self.assertNotIn('rootMargin: "200%"', site_js)
        self.assertNotIn("root: document", site_js)
        self.assertNotIn("io.observe(document.body)", site_js)

    def test_hours_next_opening_uses_open_hour_not_close(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        next_opening = site_js.split("function nextOpening", 1)[1].split(
            "function computeStatus", 1
        )[0]
        self.assertIn('return label + " " + fmtTime(HOURS[d][0]);', next_opening)
        self.assertIn('return "today " + fmtTime(today[0]);', next_opening)
        self.assertNotIn("fmtTime(HOURS[d][1])", next_opening)
        self.assertNotIn("fmtTime(today[1])", next_opening)
        self.assertNotIn("HOURS[d][1]", next_opening)

    def test_hours_open_flag_is_boolean(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertEqual(site_js.count("{ open: true,"), 2)
        self.assertEqual(site_js.count("{ open: false,"), 1)
        self.assertIn(
            'el.classList.add(s.open ? "is-open" : "is-closed")',
            site_js,
        )
        self.assertNotIn('open: "true"', site_js)
        self.assertNotIn("open: 1", site_js)
        self.assertNotIn("open: true, text: \"Closed", site_js)

    def test_watchdog_analytics_check_is_if_else(self):
        self.assertIn(
            'if grep -Eqi "posthog|google-analytics|assets.emergent.sh|session.?record" /tmp/p.html; then',
            WATCHDOG,
        )
        self.assertIn(
            'note "✅ No blocked analytics or preview instrumentation detected."',
            WATCHDOG,
        )
        analytics_block = WATCHDOG.split(
            "# 4) Block known third-party instrumentation from silently returning.",
            1,
        )[1].split("# 5)", 1)[0]
        before_else, after_else = analytics_block.split("else", 1)
        self.assertIn("alerts=", before_else)
        self.assertNotIn("alerts=", after_else)
        self.assertNotIn('grep -Eqi "analytics"', WATCHDOG)

    def test_watchdog_reuses_open_issue_before_create(self):
        self.assertIn('if [ -n "$existing" ]; then', WATCHDOG)
        existing = WATCHDOG.index('if [ -n "$existing" ]; then')
        comment = WATCHDOG.index(
            'gh issue comment "$existing" --repo "$GITHUB_REPOSITORY"'
        )
        create = WATCHDOG.index(
            'gh issue create --repo "$GITHUB_REPOSITORY" --title "$title"'
        )
        self.assertLess(existing, comment)
        self.assertLess(comment, create)
        self.assertIn(
            'else\n              gh issue create --repo "$GITHUB_REPOSITORY" --title "$title" --body "$body" || true',
            WATCHDOG,
        )
        self.assertNotIn("gh issue create --repo", WATCHDOG.split('if [ -n "$existing" ]', 1)[0])

    def test_site_runtime_is_three_isolated_iifes(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        blocks = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(len(blocks), 3)
        hours, reveal, nav = blocks
        self.assertIn("var HOURS = {", hours)
        self.assertIn("function computeStatus()", hours)
        self.assertNotIn("IntersectionObserver", hours)
        self.assertNotIn("nav-toggle", hours)
        self.assertIn("new IntersectionObserver", reveal)
        self.assertIn('querySelectorAll(".reveal")', reveal)
        self.assertNotIn("HOURS", reveal)
        self.assertNotIn("nav-toggle", reveal)
        self.assertIn('document.querySelector(".nav-toggle")', nav)
        self.assertIn('bar.classList.toggle("is-open")', nav)
        self.assertNotIn("HOURS", nav)
        self.assertNotIn("IntersectionObserver", nav)
        self.assertNotIn("data-hours-pill", nav)

    def test_weekday_map_has_no_sunday_fallback(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("day: wdMap[map.weekday],", site_js)
        self.assertNotIn("wdMap[map.weekday] || 0", site_js)
        self.assertNotIn("wdMap[map.weekday] || 1", site_js)
        self.assertNotIn("map.weekday || \"Sun\"", site_js)
        self.assertNotIn("wdMap[map.weekday] ?? 0", site_js)
        self.assertNotIn("HOURS[now.day] || HOURS[0]", site_js)

    def test_nav_expanded_state_uses_toggle_return_value(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn(
            'var open = bar.classList.toggle("is-open");\n'
            '    btn.setAttribute("aria-expanded", open ? "true" : "false");',
            site_js,
        )
        self.assertNotIn('bar.classList.contains("is-open")', site_js)
        self.assertNotIn('getAttribute("aria-expanded")', site_js)
        self.assertNotIn('aria-expanded", "true"', site_js)
        self.assertNotIn("preventDefault(", site_js)

    def test_watchdog_issue_writes_are_gated_on_alerts(self):
        before, after = WATCHDOG.split('if [ -n "$alerts" ]; then', 1)
        self.assertNotIn("gh issue", before)
        self.assertIn("gh issue comment", after)
        self.assertIn("gh issue create", after)
        self.assertEqual(WATCHDOG.count('if [ -n "$alerts" ]; then'), 1)
        self.assertNotIn('if [ -z "$alerts" ]', WATCHDOG)
        self.assertNotIn("gh issue create", before)

    def test_watchdog_issue_list_jq_selects_first_number_or_empty(self):
        self.assertIn(
            'existing=$(gh issue list --repo "$GITHUB_REPOSITORY" --state open --search "in:title $title" --json number --jq \'.[0].number\' 2>/dev/null || echo "")',
            WATCHDOG,
        )
        self.assertIn("--jq '.[0].number'", WATCHDOG)
        self.assertIn('2>/dev/null || echo ""', WATCHDOG)
        list_line = [
            line
            for line in WATCHDOG.splitlines()
            if "gh issue list" in line
        ]
        self.assertEqual(len(list_line), 1)
        self.assertIn('|| echo ""', list_line[0])
        self.assertNotIn("|| echo 0", list_line[0])
        self.assertNotIn("|| echo 1", list_line[0])
        self.assertNotIn("--jq '.[].number'", WATCHDOG)
        self.assertNotIn("--jq '.[-1].number'", WATCHDOG)

    def test_watchdog_order_destination_check_is_if_else(self):
        self.assertIn(
            "if grep -Eiq 'stripe|clover\\.com|doordash|ubereats|skipthedishes' /tmp/p.html; then",
            WATCHDOG,
        )
        order_block = WATCHDOG.split(
            "# 5) Flag accidental third-party order destinations.",
            1,
        )[1].split("# 6)", 1)[0]
        before_else, after_else = order_block.split("else", 1)
        self.assertIn("alerts=", before_else)
        self.assertNotIn("alerts=", after_else)
        self.assertIn(
            'note "✅ No third-party order destinations detected (visit-only)."',
            after_else,
        )
        self.assertNotIn('grep -Eiq "order"', WATCHDOG)
        self.assertNotIn("doordash.com", order_block)

    def test_hours_open_returns_do_not_use_next_opening(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        compute = site_js.split("function computeStatus()", 1)[1].split(
            "function render()", 1
        )[0]
        open_branch, closed_branch = compute.split("return { open: false", 1)
        self.assertIn("open: true", open_branch)
        self.assertNotIn("nextOpening", open_branch)
        self.assertNotIn("Closed", open_branch)
        self.assertIn("nextOpening(now)", closed_branch)
        self.assertIn(
            'text: "Closed — opens " + nextOpening(now)',
            compute,
        )
        self.assertNotIn("Open now", closed_branch)

    def test_hours_status_class_follows_open_boolean(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        render = site_js.split("function render()", 1)[1].split(
            "setInterval(render, 60000)", 1
        )[0]
        self.assertIn(
            'el.classList.add(s.open ? "is-open" : "is-closed")',
            render,
        )
        self.assertIn(
            'el.classList.remove("is-open", "is-closed")',
            render,
        )
        self.assertLess(
            render.index('el.classList.remove("is-open", "is-closed")'),
            render.index('el.classList.add(s.open ? "is-open" : "is-closed")'),
        )
        self.assertNotIn("s.text.indexOf", site_js)
        self.assertNotIn("s.text.includes", site_js)
        self.assertNotIn("el.className =", site_js)
        self.assertNotIn('classList.add("is-open", "is-closed")', site_js)

    def test_nav_listener_is_registered_after_missing_toggle_guard(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        nav = site_js.rsplit("(function () {", 1)[1]
        self.assertIn("if (!bar || !btn) return;", nav)
        self.assertIn('btn.addEventListener("click"', nav)
        self.assertLess(
            nav.index("if (!bar || !btn) return;"),
            nav.index('btn.addEventListener("click"'),
        )
        self.assertNotIn("document.addEventListener", site_js)
        self.assertNotIn("bar.addEventListener", site_js)
        self.assertNotIn("window.addEventListener", site_js)
        self.assertNotIn("document.body.addEventListener", site_js)

    def test_watchdog_up_check_is_if_else(self):
        self.assertIn(
            'if [ "$code" = "200" ] && grep -q "DEAR SAIGON" /tmp/p.html; then',
            WATCHDOG,
        )
        up_block = WATCHDOG.split("# 1) Website up?", 1)[1].split("# 2)", 1)[0]
        before_else, after_else = up_block.split("else", 1)
        self.assertNotIn("alerts=", before_else)
        self.assertIn("alerts=", after_else)
        self.assertIn('note "✅ Website up (HTTP $code)"', before_else)
        self.assertIn("Website DOWN or broken", after_else)
        self.assertNotIn('grep -q "dear saigon"', WATCHDOG)

    def test_watchdog_greps_only_saved_homepage_html(self):
        greps = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bgrep\b", line)
        ]
        self.assertEqual(len(greps), 6)
        for line in greps:
            self.assertIn("/tmp/p.html", line)
            self.assertNotIn("$SITE", line)
            self.assertNotIn("$DOMAIN", line)
            self.assertNotRegex(line, r"grep\b[^;\n]*\smenu\.html\s*$")
        after_curl = WATCHDOG.split(
            'code=$(curl -s -o /tmp/p.html -w "%{http_code}" -L "$SITE" || echo 000)',
            1,
        )[1]
        self.assertNotIn("curl", after_curl)
        self.assertNotIn("wget", after_curl)

    def test_watchdog_issue_list_does_not_request_bodies(self):
        list_line = [
            line for line in WATCHDOG.splitlines() if "gh issue list" in line
        ]
        self.assertEqual(len(list_line), 1)
        self.assertIn("--json number", list_line[0])
        self.assertNotIn("--json body", WATCHDOG)
        self.assertNotIn("--json title", WATCHDOG)
        self.assertNotIn(".[0].body", WATCHDOG)
        self.assertNotIn("cat /tmp/p.html", WATCHDOG)
        self.assertNotIn("$(< /tmp/p.html)", WATCHDOG)

    def test_reveal_fail_open_returns_before_observer(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        blocks = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(len(blocks), 3)
        reveal = blocks[1]
        before_observer, after_observer = reveal.split("new IntersectionObserver", 1)
        self.assertIn('e.classList.add("in");', before_observer)
        self.assertIn("return;", before_observer)
        self.assertEqual(before_observer.count("return;"), 1)
        self.assertLess(
            before_observer.index('e.classList.add("in");'),
            before_observer.index("return;"),
        )
        self.assertNotIn("io.observe", before_observer)
        self.assertIn("io.observe(e)", after_observer)
        self.assertNotIn('e.classList.remove("in")', reveal)
        self.assertNotIn("e.hidden = true", reveal)

    def test_hours_missing_window_cannot_return_open(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        compute = site_js.split("function computeStatus()", 1)[1].split(
            "function render()", 1
        )[0]
        self.assertIn(
            "if (today && now.minutes >= today[0] * 60 && now.minutes < today[1] * 60)",
            compute,
        )
        after_open = compute.split(
            'return { open: true, text: "Open now · until " + fmtTime(today[1]) };',
            1,
        )[1]
        self.assertIn(
            'return { open: false, text: "Closed — opens " + nextOpening(now) };',
            after_open,
        )
        self.assertNotIn("open: true", after_open)
        self.assertNotIn("today || [", compute)
        self.assertNotIn("today || HOURS[", compute)
        self.assertNotIn("HOURS[now.day] || HOURS[", compute)

    def test_hours_does_not_export_runtime_to_window(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertIn("var HOURS = {", site_js)
        self.assertIn("function computeStatus()", site_js)
        for banned in (
            "window.HOURS",
            "window.computeStatus",
            "window.render",
            "window.torontoNow",
            "window.nextOpening",
            "globalThis.HOURS",
            "self.HOURS",
            "exports.",
            "module.exports",
        ):
            self.assertNotIn(banned, site_js, banned)
        self.assertNotIn("DEAR_SAIGON_MENU", site_js)
        self.assertNotIn("menuApp", site_js)

    def test_hours_today_label_requires_a_todays_window(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        next_opening = site_js.split("function nextOpening", 1)[1].split(
            "function computeStatus", 1
        )[0]
        self.assertIn(
            'if (today && now.minutes < today[0] * 60) return "today " + fmtTime(today[0]);',
            next_opening,
        )
        self.assertNotIn(
            'if (now.minutes < today[0] * 60) return "today "',
            next_opening,
        )
        self.assertNotIn("today || HOURS[0]", next_opening)
        self.assertNotIn("today || HOURS[2]", next_opening)
        self.assertNotIn('return "today " + fmtTime(HOURS[', next_opening)
        self.assertIn("for (var i = 1; i <= 7; i++) {", next_opening)

    def test_watchdog_issue_body_omits_fetched_html(self):
        self.assertIn(
            'body=$(printf "Automated check on %s\\n\\n%b\\nSite: %s" "$(date -u)" "$alerts" "$SITE")',
            WATCHDOG,
        )
        printf_lines = [
            line for line in WATCHDOG.splitlines() if "body=$(printf" in line
        ]
        self.assertEqual(len(printf_lines), 1)
        self.assertNotIn("/tmp/p.html", printf_lines[0])
        self.assertNotIn("cat ", printf_lines[0])
        issue_block = WATCHDOG.split('if [ -n "$alerts" ]; then', 1)[1]
        self.assertNotIn("/tmp/p.html", issue_block)
        self.assertNotIn("p.html", issue_block)
        self.assertNotIn("base64", issue_block)
        self.assertNotIn("$(< /tmp/", issue_block)

    def test_watchdog_curl_flags_are_read_only_get(self):
        curl_lines = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bcurl\b", line)
        ]
        self.assertEqual(len(curl_lines), 1)
        curl = curl_lines[0]
        self.assertIn(
            'curl -s -o /tmp/p.html -w "%{http_code}" -L "$SITE"',
            curl,
        )
        for banned in (
            "-X POST",
            "-X PUT",
            "-X PATCH",
            "-X DELETE",
            "-X GET",
            "--data",
            "-d ",
            "-F ",
            "--form",
            "-T ",
            "--upload",
            "--data-binary",
            "--insecure",
            " -k ",
            "--proxy",
        ):
            self.assertNotIn(banned, curl, banned)
        self.assertNotIn("curl -k", curl)

    def test_hours_parseint_has_no_numeric_fallback(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        toronto = site_js.split("function torontoNow()", 1)[1].split(
            "function fmtTime", 1
        )[0]
        self.assertIn(
            "minutes: (parseInt(map.hour, 10) % 24) * 60 + parseInt(map.minute, 10)",
            toronto,
        )
        self.assertIn("parseInt(map.hour, 10)", toronto)
        self.assertIn("parseInt(map.minute, 10)", toronto)
        self.assertNotIn("|| 0", toronto)
        self.assertNotIn("|| 11", toronto)
        self.assertNotIn("?? 0", toronto)
        self.assertNotIn('|| "0"', toronto)
        self.assertNotIn("map.hour ||", toronto)
        self.assertNotIn("map.minute ||", toronto)
        self.assertNotIn("Number(map.hour)", toronto)

    def test_hours_soon_fallback_is_after_the_week_loop(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        next_opening = site_js.split("function nextOpening", 1)[1].split(
            "function computeStatus", 1
        )[0]
        before_loop, after_loop = next_opening.split(
            "for (var i = 1; i <= 7; i++) {", 1
        )
        self.assertIn(
            'if (today && now.minutes < today[0] * 60) return "today " + fmtTime(today[0]);',
            before_loop,
        )
        self.assertNotIn('return "soon";', before_loop)
        success, after_success = after_loop.split(
            'return label + " " + fmtTime(HOURS[d][0]);', 1
        )
        self.assertIn("if (HOURS[d]) {", success)
        self.assertNotIn('return "soon";', success)
        self.assertIn('return "soon";', after_success)
        self.assertNotIn('return "today"', after_success)
        self.assertNotIn("DAY_NAMES[0]", after_success)
        self.assertNotIn("HOURS[0]", after_success)
        self.assertNotIn("fmtTime(11)", after_success)

    def test_hours_status_text_is_not_a_document_query(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        render = site_js.split("function render()", 1)[1].split(
            "render();\n  setInterval", 1
        )[0]
        self.assertIn('var t = el.querySelector(".status-text");', render)
        self.assertIn("if (t) t.textContent = s.text;", render)
        self.assertNotIn('document.querySelector(".status-text")', site_js)
        self.assertNotIn('document.querySelectorAll(".status-text")', site_js)
        self.assertNotIn('document.getElementById("status-text")', site_js)
        self.assertNotIn("getElementsByClassName", site_js)
        self.assertNotIn("getElementsByTagName", site_js)

    def test_hours_iife_has_no_event_listeners(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        blocks = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(len(blocks), 3)
        hours = blocks[0]
        self.assertIn("var HOURS = {", hours)
        self.assertIn("setInterval(render, 60000)", hours)
        self.assertIn('querySelectorAll("[data-hours-pill]")', hours)
        self.assertNotIn("addEventListener", hours)
        self.assertNotIn("onclick", hours)
        self.assertNotIn("onload", hours)
        self.assertNotIn("onerror", hours)
        self.assertNotIn("attachEvent", hours)

    def test_reveal_adds_in_before_unobserve(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        blocks = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(len(blocks), 3)
        reveal = blocks[1]
        before_observer, callback = reveal.split("new IntersectionObserver", 1)
        self.assertNotIn("unobserve", before_observer)
        self.assertIn('el.classList.add("in");', callback)
        self.assertIn("io.unobserve(el);", callback)
        self.assertLess(
            callback.index('el.classList.add("in");'),
            callback.index("io.unobserve(el);"),
        )
        self.assertNotIn('el.classList.remove("in")', callback)
        self.assertNotIn("el.hidden = true", callback)

    def test_watchdog_does_not_execute_fetched_html(self):
        for banned in (
            "source /tmp/p.html",
            ". /tmp/p.html",
            "bash /tmp/p.html",
            "sh /tmp/p.html",
            "python3 /tmp/p.html",
            "python /tmp/p.html",
            'eval "$(cat /tmp/p.html)"',
            "eval $(cat /tmp/p.html)",
            "chmod +x /tmp/p.html",
            "curl | sh",
            "curl | bash",
            "| bash",
            "| sh",
            "| python",
        ):
            self.assertNotIn(banned, WATCHDOG, banned)
        self.assertNotIn("tee /tmp/p.html", WATCHDOG)
        self.assertNotIn("cp /tmp/p.html", WATCHDOG)

    def test_watchdog_dns_uses_domain_not_site(self):
        dns_block = WATCHDOG.split("# 2) Observe custom-domain DNS", 1)[1].split(
            "# 3)", 1
        )[0]
        self.assertIn("socket.gethostbyname('$DOMAIN')", dns_block)
        self.assertIn('DOMAIN="dearsaigonburlington.com"', WATCHDOG)
        self.assertNotIn("$SITE", dns_block)
        self.assertNotIn("SITE", dns_block)
        self.assertNotIn("github.io", dns_block)
        self.assertNotIn("curl", dns_block)
        self.assertNotIn("/tmp/p.html", dns_block)
        self.assertNotIn("alerts=", dns_block)

    def test_watchdog_token_is_not_echoed(self):
        for banned in (
            "echo $GH_TOKEN",
            'echo "$GH_TOKEN"',
            "printenv GH_TOKEN",
            "printenv GITHUB_TOKEN",
            "env | grep",
            "echo $GITHUB_TOKEN",
        ):
            self.assertNotIn(banned, WATCHDOG, banned)
        summary_writes = [
            line for line in WATCHDOG.splitlines() if "GITHUB_STEP_SUMMARY" in line
        ]
        self.assertGreaterEqual(len(summary_writes), 1)
        for line in summary_writes:
            self.assertNotIn("GH_TOKEN", line)
            self.assertNotIn("github.token", line)
            self.assertNotIn("/tmp/p.html", line)

    def test_hours_clock_return_is_day_and_minutes_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        toronto = site_js.split("function torontoNow()", 1)[1].split(
            "function fmtTime", 1
        )[0]
        self.assertIn(
            "return {\n"
            "      day: wdMap[map.weekday],\n"
            "      minutes: (parseInt(map.hour, 10) % 24) * 60 + parseInt(map.minute, 10)\n"
            "    };",
            toronto,
        )
        self.assertNotIn("open:", toronto)
        self.assertNotIn("second:", toronto)
        self.assertNotIn("ampm:", toronto)
        self.assertNotIn("getDay(", toronto)
        self.assertNotIn("map.dayPeriod", toronto)
        self.assertNotIn("map.literal", toronto)

    def test_hours_compute_status_is_only_called_from_render(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertEqual(site_js.count("computeStatus()"), 2)
        render = site_js.split("function render()", 1)[1].split(
            "render();\n  setInterval", 1
        )[0]
        self.assertIn("var s = computeStatus();", render)
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertIn("function computeStatus()", hours)
        self.assertNotIn("computeStatus", reveal)
        self.assertNotIn("computeStatus", nav)
        self.assertNotIn("torontoNow()", reveal)
        self.assertNotIn("torontoNow()", nav)

    def test_reveal_fail_open_does_not_delay_or_unobserve(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        blocks = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(len(blocks), 3)
        reveal = blocks[1]
        before_observer, callback = reveal.split("new IntersectionObserver", 1)
        self.assertIn('e.classList.add("in");', before_observer)
        self.assertIn("return;", before_observer)
        self.assertNotIn("transitionDelay", before_observer)
        self.assertNotIn("unobserve", before_observer)
        self.assertNotIn("observe(", before_observer)
        self.assertNotIn("disconnect", before_observer)
        self.assertIn("transitionDelay", callback)
        self.assertIn("io.unobserve(el);", callback)

    def test_reveal_iife_has_no_listeners_or_timers(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        blocks = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(len(blocks), 3)
        reveal = blocks[1]
        self.assertIn("new IntersectionObserver", reveal)
        self.assertIn('querySelectorAll(".reveal")', reveal)
        for banned in (
            "addEventListener",
            "onclick",
            "onscroll",
            "onresize",
            "setInterval",
            "setTimeout",
            "requestAnimationFrame",
            "fetch(",
            "innerHTML",
        ):
            self.assertNotIn(banned, reveal, banned)

    def test_nav_iife_does_not_poll_or_write_status(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        blocks = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(len(blocks), 3)
        nav = blocks[2]
        self.assertIn('bar.classList.toggle("is-open")', nav)
        self.assertIn('btn.addEventListener("click"', nav)
        for banned in (
            "setInterval",
            "setTimeout",
            "textContent",
            "computeStatus",
            "torontoNow",
            "data-hours-pill",
            "status-text",
            "menuApp",
            "IntersectionObserver",
        ):
            self.assertNotIn(banned, nav, banned)

    def test_watchdog_token_appears_only_in_env(self):
        self.assertEqual(WATCHDOG.count("GH_TOKEN"), 1)
        self.assertEqual(WATCHDOG.count("${{ github.token }}"), 1)
        self.assertIn("GH_TOKEN: ${{ github.token }}", WATCHDOG)
        run_script = WATCHDOG.split("run: |", 1)[1]
        self.assertNotIn("GH_TOKEN", run_script)
        self.assertNotIn("github.token", run_script)
        self.assertNotIn("Authorization", run_script)
        self.assertNotIn("--token", run_script)

    def test_watchdog_fetched_html_is_not_persisted_outside_tmp(self):
        self.assertEqual(WATCHDOG.count("/tmp/p.html"), 7)
        self.assertIn(
            'curl -s -o /tmp/p.html -w "%{http_code}" -L "$SITE"',
            WATCHDOG,
        )
        for banned in (
            "GITHUB_ENV",
            "GITHUB_OUTPUT",
            "GITHUB_WORKSPACE",
            "GITHUB_PATH",
            "upload-artifact",
            "actions/upload",
            "$HOME/",
            "mv /tmp/p.html",
            "cp /tmp/p.html",
            "tee /tmp/p.html",
            "/tmp/p.js",
            "/tmp/p.sh",
        ):
            self.assertNotIn(banned, WATCHDOG, banned)

    def test_hours_table_keys_are_zero_through_six(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours_obj = site_js.split("var HOURS = {", 1)[1].split("};", 1)[0]
        keys = [int(k) for k in re.findall(r"^\s*(-?\d+)\s*:", hours_obj, re.M)]
        self.assertEqual(keys, [0, 1, 2, 3, 4, 5, 6])
        self.assertNotIn("7:", hours_obj)
        self.assertNotIn("8:", hours_obj)
        self.assertNotIn("-1:", hours_obj)
        self.assertNotIn("24:", hours_obj)
        self.assertNotIn("Sun:", hours_obj)
        self.assertNotIn("Monday:", hours_obj)

    def test_hours_iife_does_not_read_location_or_menu_dom(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertIn("var HOURS = {", hours)
        for banned in (
            "location.hash",
            "location.search",
            "location.href",
            "history.",
            "menuApp",
            "menuChips",
            "menuSearch",
            "vegFilter",
            "getElementById",
            "DEAR_SAIGON_MENU",
        ):
            self.assertNotIn(banned, hours, banned)
        self.assertNotIn("location.hash", reveal)
        self.assertNotIn("location.hash", nav)

    def test_hours_iife_selectors_are_pills_and_status_text(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, _, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(
            re.findall(r'querySelectorAll\("([^"]+)"\)', hours),
            ["[data-hours-pill]"],
        )
        self.assertEqual(
            re.findall(r'(?<!All)querySelector\("([^"]+)"\)', hours),
            [".status-text"],
        )
        self.assertIn('el.querySelector(".status-text")', hours)
        self.assertNotIn('document.querySelector(".status-text")', hours)
        self.assertNotIn("querySelectorAll('*')", hours)
        self.assertNotIn("querySelectorAll(\"*\")", hours)

    def test_reveal_iife_only_selects_reveal_nodes(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, reveal, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(
            re.findall(r'querySelectorAll\("([^"]+)"\)', reveal),
            [".reveal"],
        )
        self.assertEqual(
            re.findall(r'(?<!All)querySelector\("([^"]+)"\)', reveal),
            [],
        )
        self.assertNotIn("getElementById", reveal)
        self.assertNotIn("data-hours-pill", reveal)
        self.assertNotIn("menuApp", reveal)
        self.assertNotIn("status-text", reveal)
        self.assertNotIn("querySelectorAll('*')", reveal)

    def test_nav_set_attribute_is_aria_expanded_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        attrs = re.findall(r'setAttribute\("([^"]+)"', site_js)
        self.assertEqual(attrs, ["aria-expanded"])
        _, _, nav = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertIn(
            'btn.setAttribute("aria-expanded", open ? "true" : "false")',
            nav,
        )
        for banned in (
            "onclick",
            "href",
            "src",
            "srcdoc",
            "style",
            "aria-pressed",
        ):
            self.assertNotIn(f'setAttribute("{banned}"', site_js, banned)
        self.assertNotIn("setAttribute(open", site_js)

    def test_watchdog_domain_is_hostname_not_a_url(self):
        self.assertIn('DOMAIN="dearsaigonburlington.com"', WATCHDOG)
        self.assertNotIn('DOMAIN="https://', WATCHDOG)
        self.assertNotIn('DOMAIN="http://', WATCHDOG)
        self.assertNotIn("DOMAIN=$SITE", WATCHDOG)
        self.assertIn(
            'SITE="https://skywalker8888.github.io/dear-saigon-landing/"',
            WATCHDOG,
        )
        self.assertNotIn('SITE="https://dearsaigonburlington.com', WATCHDOG)
        self.assertNotIn("SITE=$DOMAIN", WATCHDOG)
        self.assertNotIn("curl $DOMAIN", WATCHDOG)
        self.assertNotIn('curl "$DOMAIN"', WATCHDOG)

    def test_watchdog_python_is_dns_lookup_only(self):
        py_lines = [
            line.strip()
            for line in WATCHDOG.splitlines()
            if re.search(r"\bpython3\b", line)
        ]
        self.assertEqual(len(py_lines), 1)
        py = py_lines[0]
        self.assertIn("import socket,sys", py)
        self.assertIn("socket.gethostbyname('$DOMAIN')", py)
        self.assertNotIn("$SITE", py)
        self.assertNotIn("/tmp/p.html", py)
        self.assertNotIn("urllib", py)
        self.assertNotIn("subprocess", py)
        self.assertNotIn("os.system", py)
        self.assertNotIn("open(", py)
        self.assertEqual(WATCHDOG.count("python3"), 1)

    def test_hours_classlist_tokens_are_open_closed_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, _, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        tokens = re.findall(
            r'classList\.(?:add|remove|toggle|contains|replace)\(([^)]+)\)',
            hours,
        )
        self.assertEqual(
            tokens,
            ['"is-open", "is-closed"', 's.open ? "is-open" : "is-closed"'],
        )
        self.assertNotIn("is-schedule", hours)
        self.assertNotIn('classList.add("in")', hours)
        self.assertNotIn("className =", hours)
        self.assertNotIn("classList.add(s.text", hours)
        self.assertNotIn("classList.toggle(\"is-open\")", hours)

    def test_nav_iife_selectors_are_topbar_and_toggle(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, _, nav = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertEqual(
            re.findall(r'(?<!All)querySelector\("([^"]+)"\)', nav),
            [".topbar", ".nav-toggle"],
        )
        self.assertEqual(re.findall(r'querySelectorAll\("([^"]+)"\)', nav), [])
        self.assertNotIn("getElementById", nav)
        self.assertNotIn("data-hours-pill", nav)
        self.assertNotIn("menuApp", nav)
        self.assertNotIn("querySelectorAll", nav)
        self.assertNotIn("querySelector(open", nav)
        self.assertNotIn("querySelector(bar", nav)

    def test_hours_clock_option_keys_are_exact(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        options = site_js.split("new Intl.DateTimeFormat(", 1)[1].split(
            ").formatToParts", 1
        )[0]
        keys = re.findall(r"^\s*([A-Za-z0-9]+):", options, re.M)
        self.assertEqual(
            keys,
            ["timeZone", "weekday", "hour", "minute", "hour12"],
        )
        self.assertIn('timeZone: "America/Toronto"', options)
        self.assertIn('weekday: "short"', options)
        self.assertIn('hour: "numeric"', options)
        self.assertIn('minute: "numeric"', options)
        self.assertIn("hour12: false", options)
        self.assertNotIn("second:", options)
        self.assertNotIn("dayPeriod:", options)
        self.assertNotIn("timeZoneName:", options)
        self.assertNotIn("fractionalSecondDigits", options)
        self.assertEqual(site_js.count("new Intl.DateTimeFormat("), 1)

    def test_watchdog_site_and_domain_are_assigned_once(self):
        self.assertEqual(len(re.findall(r'^\s*SITE=', WATCHDOG, re.M)), 1)
        self.assertEqual(len(re.findall(r'^\s*DOMAIN=', WATCHDOG, re.M)), 1)
        self.assertEqual(
            WATCHDOG.count(
                'SITE="https://skywalker8888.github.io/dear-saigon-landing/"'
            ),
            1,
        )
        self.assertEqual(
            WATCHDOG.count('DOMAIN="dearsaigonburlington.com"'),
            1,
        )
        self.assertNotIn("SITE=$", WATCHDOG)
        self.assertNotIn("DOMAIN=$", WATCHDOG)
        self.assertNotIn("SITE+=", WATCHDOG)
        self.assertNotIn("DOMAIN+=", WATCHDOG)

    def test_watchdog_curl_has_no_auth_or_header_injection(self):
        curl_lines = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bcurl\b", line)
        ]
        self.assertEqual(len(curl_lines), 1)
        curl = curl_lines[0]
        for banned in (
            " -u ",
            "--user",
            " -H ",
            "--header",
            "Authorization",
            "Bearer",
            "GH_TOKEN",
            "github.token",
            "--oauth2-bearer",
            "--anyauth",
            "--netrc",
            "-n ",
        ):
            self.assertNotIn(banned, curl, banned)
        self.assertNotIn("$DOMAIN", curl)
        self.assertIn('"$SITE"', curl)

    def test_reveal_classlist_tokens_are_in_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, reveal, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        tokens = re.findall(
            r'classList\.(?:add|remove|toggle|contains|replace)\(([^)]+)\)',
            reveal,
        )
        self.assertEqual(tokens, ['"in"', '"in"'])
        self.assertNotIn("is-open", reveal)
        self.assertNotIn("is-closed", reveal)
        self.assertNotIn("data-hours-pill", reveal)
        self.assertNotIn("className =", reveal)
        self.assertNotIn("classList.remove", reveal)

    def test_nav_classlist_tokens_are_is_open_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, _, nav = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        tokens = re.findall(
            r'classList\.(?:add|remove|toggle|contains|replace)\(([^)]+)\)',
            nav,
        )
        self.assertEqual(tokens, ['"is-open"'])
        self.assertIn('bar.classList.toggle("is-open")', nav)
        self.assertNotIn("is-closed", nav)
        self.assertNotIn('classList.add("in")', nav)
        self.assertNotIn("className =", nav)
        self.assertNotIn("btn.classList", nav)
        self.assertNotIn("document.body.classList", nav)

    def test_watchdog_dns_failure_does_not_append_alerts(self):
        dns_block = WATCHDOG.split(
            "# 2) Observe custom-domain DNS", 1
        )[1].split("# 3)", 1)[0]
        self.assertNotIn("alerts=", dns_block)
        self.assertNotIn("alerts+=", dns_block)
        self.assertIn(
            "does not currently resolve. No action is authorized by this check.",
            dns_block,
        )
        self.assertIn(
            "This check does not authorize a Pages or DNS change.",
            dns_block,
        )
        self.assertNotIn("gh issue", dns_block)
        self.assertNotIn("curl", dns_block)

    def test_hours_clock_constructs_date_only_for_toronto_parts(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertEqual(site_js.count("new Date()"), 1)
        self.assertEqual(site_js.count("new Date"), 1)
        self.assertIn("formatToParts(new Date())", site_js)
        self.assertNotIn("new Date().", site_js)
        self.assertNotIn("new Date(map", site_js)
        self.assertNotIn("Date.parse", site_js)
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertIn("formatToParts(new Date())", hours)
        self.assertNotIn("new Date", reveal)
        self.assertNotIn("new Date", nav)

    def test_hours_iife_does_not_write_styles_or_attributes(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, _, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertIn("t.textContent = s.text", hours)
        self.assertNotIn("style.", hours)
        self.assertNotIn("cssText", hours)
        self.assertNotIn("setAttribute", hours)
        self.assertNotIn("removeAttribute", hours)
        self.assertNotIn("setProperty", hours)
        self.assertNotIn("innerText", hours)
        self.assertNotIn("outerHTML", hours)

    def test_reveal_style_write_is_transition_delay_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(re.findall(r"\.style\.(\w+)", reveal), ["transitionDelay"])
        self.assertIn(
            'el.style.transitionDelay = Math.min(group, 6) * 70 + "ms";',
            reveal,
        )
        self.assertNotIn("cssText", reveal)
        self.assertNotIn("style.setProperty", reveal)
        self.assertNotIn("el.style =", reveal)
        self.assertNotIn("e.style.", reveal)
        self.assertNotIn("style.", nav)

    def test_reveal_observe_is_outside_intersection_callback(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, reveal, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        callback = reveal.split(
            "new IntersectionObserver(function (entries) {", 1
        )[1].split("}, { threshold", 1)[0]
        self.assertIn("io.unobserve(el);", callback)
        self.assertNotIn("io.observe", callback)
        self.assertNotIn(".observe(", callback)
        self.assertIn("els.forEach(function (e) { io.observe(e); });", reveal)
        self.assertLess(
            reveal.index("}, { threshold"),
            reveal.index("io.observe(e)"),
        )

    def test_watchdog_issue_subcommands_are_exactly_list_comment_create(self):
        subs = re.findall(r"\bgh issue (\S+)", WATCHDOG)
        self.assertEqual(subs, ["list", "comment", "create"])
        self.assertEqual(WATCHDOG.count("gh issue list"), 1)
        self.assertEqual(WATCHDOG.count("gh issue comment"), 1)
        self.assertEqual(WATCHDOG.count("gh issue create"), 1)
        self.assertNotIn("gh issue pin", WATCHDOG)
        self.assertNotIn("gh issue transfer", WATCHDOG)
        self.assertNotIn("gh issue develop", WATCHDOG)

    def test_watchdog_issue_title_is_assigned_inside_alert_gate(self):
        before, after = WATCHDOG.split('if [ -n "$alerts" ]; then', 1)
        self.assertNotIn('title="', before)
        self.assertNotIn("--title", before)
        self.assertIn('title="Dear Saigon watchdog: action needed"', after)
        self.assertEqual(len(re.findall(r"^\s*title=", WATCHDOG, re.M)), 1)
        self.assertIn('gh issue create --repo "$GITHUB_REPOSITORY" --title "$title"', after)
        self.assertNotIn("--title $title", after.replace('"$title"', ""))

    def test_watchdog_dates_are_utc_only(self):
        date_calls = re.findall(r"\$\(date[^)]*\)", WATCHDOG)
        self.assertEqual(date_calls, ["$(date -u)", "$(date -u)"])
        self.assertIn(
            'echo "## Dear Saigon watchdog — $(date -u)" >> "$GITHUB_STEP_SUMMARY"',
            WATCHDOG,
        )
        self.assertNotIn("date +", WATCHDOG)
        self.assertNotIn("TZ=", WATCHDOG)
        self.assertNotIn("timedatectl", WATCHDOG)

    def test_watchdog_has_no_actions_and_a_single_step(self):
        self.assertNotIn("uses:", WATCHDOG)
        self.assertNotIn("actions/", WATCHDOG)
        self.assertEqual(WATCHDOG.count("- name:"), 1)
        self.assertIn("- name: Run checks", WATCHDOG)
        self.assertEqual(len(re.findall(r"^jobs:", WATCHDOG, re.M)), 1)
        self.assertIn("jobs:\n  check:", WATCHDOG)
        self.assertNotIn("actions/checkout", WATCHDOG)
        self.assertNotIn("actions/github-script", WATCHDOG)

    def test_hours_iife_does_not_consult_motion_preferences(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(site_js.count("matchMedia"), 1)
        self.assertIn(
            'window.matchMedia("(prefers-reduced-motion: reduce)")',
            reveal,
        )
        self.assertNotIn("matchMedia", hours)
        self.assertNotIn("prefers-reduced-motion", hours)
        self.assertNotIn("matchMedia", nav)
        self.assertIn("setInterval(render, 60000)", hours)
        self.assertIn('querySelectorAll("[data-hours-pill]")', hours)

    def test_document_apis_are_isolated_per_site_iife(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(
            re.findall(r"\bdocument\.(\w+)", hours),
            ["querySelectorAll"],
        )
        self.assertEqual(
            re.findall(r"\bdocument\.(\w+)", reveal),
            ["querySelectorAll"],
        )
        self.assertEqual(
            re.findall(r"\bdocument\.(\w+)", nav),
            ["querySelector", "querySelector"],
        )
        self.assertNotIn("document.cookie", site_js)
        self.assertNotIn("document.write", site_js)
        self.assertNotIn("document.location", site_js)
        self.assertNotIn("document.getElementById", site_js)

    def test_reveal_iife_does_not_write_text_or_aria(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, reveal, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertIn('el.classList.add("in")', reveal)
        self.assertIn("el.style.transitionDelay", reveal)
        for banned in (
            "textContent",
            "innerText",
            "innerHTML",
            "setAttribute",
            "removeAttribute",
            "aria-expanded",
            "aria-pressed",
            "status-text",
        ):
            self.assertNotIn(banned, reveal, banned)

    def test_watchdog_env_is_only_github_token(self):
        env_block = WATCHDOG.split("env:", 1)[1].split("run: |", 1)[0]
        keys = re.findall(r"^\s+([A-Z0-9_]+):", env_block, re.M)
        self.assertEqual(keys, ["GH_TOKEN"])
        self.assertIn("GH_TOKEN: ${{ github.token }}", env_block)
        self.assertNotIn("secrets.", env_block)
        self.assertNotIn("GITHUB_TOKEN:", env_block)
        self.assertNotIn("PAT", env_block)
        self.assertEqual(WATCHDOG.count("\n        env:"), 1)

    def test_watchdog_fail_open_is_only_on_issue_writes(self):
        self.assertEqual(re.findall(r"\|\| true", WATCHDOG), ["|| true", "|| true"])
        self.assertIn(
            'gh issue comment "$existing" --repo "$GITHUB_REPOSITORY" --body "$body" || true',
            WATCHDOG,
        )
        self.assertIn(
            'gh issue create --repo "$GITHUB_REPOSITORY" --title "$title" --body "$body" || true',
            WATCHDOG,
        )
        curl_lines = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bcurl\b", line)
        ]
        self.assertEqual(len(curl_lines), 1)
        self.assertNotIn("|| true", curl_lines[0])
        up_block = WATCHDOG.split("# 1) Website up?", 1)[1].split("# 2)", 1)[0]
        self.assertNotIn("|| true", up_block)
        self.assertIn("|| echo 000", up_block)

    def test_watchdog_stderr_suppression_is_dns_and_issue_list_only(self):
        self.assertEqual(WATCHDOG.count("2>/dev/null"), 2)
        dns_block = WATCHDOG.split(
            "# 2) Observe custom-domain DNS", 1
        )[1].split("# 3)", 1)[0]
        self.assertIn("2>/dev/null", dns_block)
        list_lines = [
            line for line in WATCHDOG.splitlines() if "gh issue list" in line
        ]
        self.assertEqual(len(list_lines), 1)
        self.assertIn("2>/dev/null", list_lines[0])
        up_block = WATCHDOG.split("# 1) Website up?", 1)[1].split("# 2)", 1)[0]
        self.assertNotIn("2>/dev/null", up_block)
        comment_block = WATCHDOG.split("gh issue comment", 1)[1]
        self.assertNotIn("2>/dev/null", comment_block)

    def test_watchdog_workflow_name_is_exact(self):
        self.assertTrue(
            WATCHDOG.startswith("name: Dear Saigon Visit-only Watchdog\n")
        )
        self.assertEqual(
            WATCHDOG.count("name: Dear Saigon Visit-only Watchdog"), 1
        )
        self.assertIn("jobs:\n  check:", WATCHDOG)
        self.assertNotIn("jobs:\n  deploy:", WATCHDOG)
        self.assertNotIn("name: Deploy", WATCHDOG)
        self.assertIn("- name: Run checks", WATCHDOG)

    def test_pr_safety_steps_are_exactly_checkout_tests_and_diff_check(self):
        workflow = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertTrue(workflow.startswith("name: Pull request safety checks\n"))
        self.assertIn("jobs:\n  verify:", workflow)
        self.assertEqual(
            re.findall(r"^\s+- name: (.+)$", workflow, re.M),
            [
                "Check out the exact review commit",
                "Run fail-closed content and policy tests",
                "Reject whitespace errors in the pull-request diff",
            ],
        )
        self.assertEqual(workflow.count("jobs:"), 1)
        self.assertNotIn("jobs:\n  deploy:", workflow)
        self.assertNotIn("uses: actions/setup-node", workflow)
        self.assertNotIn("pip install", workflow)

    def test_reduced_motion_css_fail_opens_reveal(self):
        self.assertEqual(CSS.count("@media (prefers-reduced-motion: reduce)"), 1)
        block = CSS.split("@media (prefers-reduced-motion: reduce)", 1)[1]
        self.assertIn(".reveal { opacity: 1; transform: none; }", block)
        self.assertIn("animation: none !important", block)
        self.assertIn("transition: none !important", block)
        self.assertIn("scroll-behavior: auto !important", block)
        self.assertNotIn("opacity: 0", block)
        self.assertNotIn("visibility: hidden", block)
        self.assertNotIn("display: none", block)

    def test_watchdog_github_repository_is_only_a_repo_flag(self):
        self.assertEqual(WATCHDOG.count("GITHUB_REPOSITORY"), 3)
        self.assertEqual(
            re.findall(r'--repo "\$GITHUB_REPOSITORY"', WATCHDOG),
            ['--repo "$GITHUB_REPOSITORY"'] * 3,
        )
        curl = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bcurl\b", line)
        ][0]
        self.assertNotIn("GITHUB_REPOSITORY", curl)
        self.assertNotIn(
            "GITHUB_REPOSITORY",
            WATCHDOG.split("# 2) Observe custom-domain DNS", 1)[1].split("# 3)", 1)[0],
        )
        self.assertNotIn("$GITHUB_REPOSITORY", WATCHDOG.split("SITE=", 1)[0])
        self.assertNotIn("GITHUB_REPOSITORY", WATCHDOG.split("run: |", 1)[0])

    def test_watchdog_grep_is_not_recursive(self):
        greps = [
            line for line in WATCHDOG.splitlines() if re.search(r"\bgrep\b", line)
        ]
        self.assertEqual(len(greps), 6)
        for line in greps:
            self.assertNotIn("grep -r", line)
            self.assertNotIn("grep -R", line)
            self.assertNotIn("--recursive", line)
            self.assertNotIn("grep -Er", line)
            self.assertNotIn("grep -rE", line)
            self.assertIn("/tmp/p.html", line)

    def test_watchdog_issue_commands_are_non_interactive(self):
        issue_cmds = [
            line for line in WATCHDOG.splitlines() if "gh issue" in line
        ]
        self.assertEqual(len(issue_cmds), 3)
        for line in issue_cmds:
            for banned in (
                "--web",
                "--editor",
                "--confirm",
                "--fill",
                "--recover",
                "--assignee",
                "--label",
            ):
                self.assertNotIn(banned, line, banned)
        self.assertNotIn("GH_FORCE_TTY", WATCHDOG)
        self.assertNotIn("EDITOR=", WATCHDOG)

    def test_pr_safety_python_is_only_unittest_discover(self):
        workflow = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertEqual(workflow.count("python3"), 1)
        self.assertIn("python3 -m unittest discover -s tests -v", workflow)
        self.assertNotIn("python3 -c", workflow)
        self.assertNotIn("python3 -m pip", workflow)
        self.assertNotIn("pytest", workflow)
        self.assertNotIn("coverage", workflow)
        self.assertNotIn("pip install", workflow)

    def test_workflows_have_no_job_level_permissions(self):
        workflow_dir = ROOT / ".github" / "workflows"
        files = sorted(
            list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))
        )
        self.assertEqual(
            [path.name for path in files],
            ["pr-safety.yml", "watchdog.yml"],
        )
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertEqual(
                len(re.findall(r"^permissions:", text, re.M)),
                1,
                path.name,
            )
            self.assertEqual(
                len(re.findall(r"^[ \t]+permissions:", text, re.M)),
                0,
                path.name,
            )
            self.assertNotIn("permissions: write-all", text, path.name)
            self.assertNotIn("id-token: write", text, path.name)

    def test_hours_iife_foreach_is_clock_parts_and_pills_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(hours.count(".forEach("), 2)
        self.assertIn(
            "parts.forEach(function (p) { map[p.type] = p.value; });",
            hours,
        )
        self.assertIn(
            'document.querySelectorAll("[data-hours-pill]").forEach',
            hours,
        )
        self.assertNotIn("els.forEach", hours)
        self.assertNotIn("HOURS.forEach", hours)
        self.assertNotIn("DAY_NAMES.forEach", hours)
        self.assertNotIn("entries.forEach", hours)
        self.assertIn("entries.forEach", reveal)
        self.assertNotIn(".forEach(", nav)

    def test_nav_iife_does_not_write_markup(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, _, nav = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertIn('btn.addEventListener("click"', nav)
        self.assertIn('bar.classList.toggle("is-open")', nav)
        for banned in (
            "innerHTML",
            "outerHTML",
            "insertAdjacentHTML",
            "createElement",
            "insertBefore",
            "appendChild",
            "replaceChildren",
            "document.write",
            "textContent",
        ):
            self.assertNotIn(banned, nav, banned)

    def test_hours_iife_does_not_write_markup(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, _, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        self.assertIn("t.textContent = s.text", hours)
        for banned in (
            "innerHTML",
            "outerHTML",
            "insertAdjacentHTML",
            "createElement",
            "insertBefore",
            "appendChild",
            "replaceChildren",
            "document.write",
            "insertAdjacentText",
        ):
            self.assertNotIn(banned, hours, banned)

    def test_hours_status_payload_is_open_and_text_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, _, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        compute = hours.split("function computeStatus()", 1)[1].split(
            "function render()", 1
        )[0]
        self.assertEqual(
            re.findall(r"return \{([^}]+)\}", compute),
            [
                ' open: true, text: "Open now · closes " + fmtTime(today[1]) ',
                ' open: true, text: "Open now · until " + fmtTime(today[1]) ',
                ' open: false, text: "Closed — opens " + nextOpening(now) ',
            ],
        )
        self.assertNotIn("html:", compute)
        self.assertNotIn("href:", compute)
        self.assertNotIn("innerHTML", compute)
        render = hours.split("function render()", 1)[1]
        self.assertIn('el.classList.add(s.open ? "is-open" : "is-closed")', render)
        self.assertIn("t.textContent = s.text", render)
        self.assertNotIn("s.html", hours)
        self.assertNotIn("s.href", hours)
        self.assertNotIn("s.innerHTML", hours)

    def test_reveal_iife_foreach_is_els_and_entries_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(reveal.count(".forEach("), 3)
        self.assertIn(
            'els.forEach(function (e) { e.classList.add("in"); });',
            reveal,
        )
        self.assertIn("entries.forEach(function (entry) {", reveal)
        self.assertIn("els.forEach(function (e) { io.observe(e); });", reveal)
        self.assertNotIn("HOURS.forEach", reveal)
        self.assertNotIn("parts.forEach", reveal)
        self.assertNotIn("[data-hours-pill]", reveal)
        self.assertNotIn("DAY_NAMES.forEach", reveal)
        self.assertNotIn(".forEach(", nav)
        self.assertEqual(hours.count(".forEach("), 2)

    def test_site_window_api_is_reveal_match_media_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(re.findall(r"\bwindow\.(\w+)", site_js), ["matchMedia"])
        self.assertEqual(
            re.findall(r'"(\w+)" in window', site_js),
            ["IntersectionObserver"],
        )
        self.assertIn(
            'window.matchMedia("(prefers-reduced-motion: reduce)")',
            reveal,
        )
        self.assertIn('"IntersectionObserver" in window', reveal)
        self.assertNotIn("window.", hours)
        self.assertNotIn("window.", nav)
        self.assertNotIn("window.location", site_js)
        self.assertNotIn("window.open", site_js)
        self.assertNotIn("window.HOURS", site_js)
        self.assertNotIn("window.render", site_js)

    def test_watchdog_greps_are_exactly_the_six_homepage_checks(self):
        greps = [
            line.strip()
            for line in WATCHDOG.splitlines()
            if re.search(r"\bgrep\b", line)
        ]
        self.assertEqual(
            greps,
            [
                'if [ "$code" = "200" ] && grep -q "DEAR SAIGON" /tmp/p.html; then',
                'if grep -Eqi "Checkout|Pay Now|ready in ~20 min|no app fees" /tmp/p.html; then',
                'elif grep -q "Online ordering is not enabled on this page." /tmp/p.html; then',
                'if grep -Eqi "posthog|google-analytics|assets.emergent.sh|session.?record" /tmp/p.html; then',
                "if grep -Eiq 'stripe|clover\\.com|doordash|ubereats|skipthedishes' /tmp/p.html; then",
                'if grep -q "menu.html" /tmp/p.html; then',
            ],
        )
        for line in greps:
            self.assertIn("/tmp/p.html", line)
            self.assertNotIn("$GITHUB_REPOSITORY", line)
            self.assertNotIn("$GH_TOKEN", line)

    def test_watchdog_has_no_matrix_needs_or_continue_on_error(self):
        pr_safety = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        for path_name, text in (
            ("watchdog.yml", WATCHDOG),
            ("pr-safety.yml", pr_safety),
        ):
            for banned in (
                "strategy:",
                "matrix:",
                "continue-on-error",
                "concurrency:",
                "needs:",
                "services:",
                "container:",
                "environment:",
            ):
                self.assertNotIn(banned, text, f"{path_name} {banned}")

    def test_watchdog_issue_search_is_title_only(self):
        self.assertIn('--search "in:title $title"', WATCHDOG)
        self.assertNotIn("in:body", WATCHDOG)
        self.assertNotIn("in:comments", WATCHDOG)
        self.assertNotIn("--search \"$alerts\"", WATCHDOG)
        self.assertNotIn("--search \"$body\"", WATCHDOG)
        self.assertNotIn("in:title $alerts", WATCHDOG)
        self.assertNotIn("/tmp/p.html", WATCHDOG.split('if [ -n "$alerts" ]; then', 1)[1])

    def test_pr_safety_has_no_env_and_checkout_with_is_fetch_depth_only(self):
        workflow = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("env:", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertEqual(workflow.count("with:"), 1)
        with_block = workflow.split("with:", 1)[1].split("- name:", 1)[0]
        self.assertEqual(
            re.findall(r"^\s+([A-Za-z0-9_-]+):", with_block, re.M),
            ["fetch-depth"],
        )
        self.assertIn("fetch-depth: 0", with_block)
        self.assertNotIn("persist-credentials:", with_block)
        self.assertNotIn("token:", with_block)
        self.assertNotIn("submodules:", with_block)
        self.assertNotIn("ssh-key:", with_block)
        self.assertEqual(re.findall(r"\bgit\s+(\S+)", workflow), ["diff"])
        self.assertIn(
            'git diff --check "origin/${{ github.base_ref }}...HEAD"',
            workflow,
        )

    def test_hours_iife_functions_are_exactly_the_clock_set(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(
            re.findall(r"function (\w+)\(", hours),
            [
                "torontoNow",
                "fmtTime",
                "nextOpening",
                "computeStatus",
                "render",
            ],
        )
        self.assertEqual(re.findall(r"function (\w+)\(", reveal), [])
        self.assertEqual(re.findall(r"function (\w+)\(", nav), [])
        self.assertNotIn("function fetch", hours)
        self.assertNotIn("function order", hours)
        self.assertNotIn("function pay", hours)
        self.assertNotIn("export ", hours)
        self.assertNotIn("module.exports", hours)
        self.assertNotIn("window.", hours)

    def test_site_constructors_are_intl_date_and_observer_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(
            re.findall(r"\bnew ([A-Za-z.]+)", hours),
            ["Intl.DateTimeFormat", "Date"],
        )
        self.assertEqual(
            re.findall(r"\bnew ([A-Za-z.]+)", reveal),
            ["IntersectionObserver"],
        )
        self.assertEqual(re.findall(r"\bnew ([A-Za-z.]+)", nav), [])
        self.assertIn('new Intl.DateTimeFormat("en-US"', hours)
        self.assertIn("formatToParts(new Date())", hours)
        self.assertIn("new IntersectionObserver(function (entries)", reveal)
        for banned in (
            "XMLHttpRequest",
            "Worker",
            "SharedWorker",
            "Blob",
            "URL",
            "Image",
            "Function",
            "Promise",
            "AbortController",
            "EventSource",
            "WebSocket",
            "MutationObserver",
            "ResizeObserver",
            "FileReader",
        ):
            self.assertNotIn(f"new {banned}", site_js, banned)

    def test_workflows_have_no_step_conditionals_or_timeouts(self):
        pr_safety = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        for path_name, text in (
            ("watchdog.yml", WATCHDOG),
            ("pr-safety.yml", pr_safety),
        ):
            self.assertEqual(
                re.findall(r"^\s+if:", text, re.M),
                [],
                path_name,
            )
            for banned in (
                "timeout-minutes:",
                "defaults:",
                "continue-on-error:",
                "cancel-in-progress:",
                "max-parallel:",
                "fail-fast:",
            ):
                self.assertNotIn(banned, text, f"{path_name} {banned}")

    def test_hours_parseint_calls_are_radix_ten_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(
            re.findall(r"parseInt\(([^)]+)\)", hours),
            ["map.hour, 10", "map.minute, 10"],
        )
        self.assertEqual(re.findall(r"parseInt\(([^)]+)\)", reveal), [])
        self.assertEqual(re.findall(r"parseInt\(([^)]+)\)", nav), [])
        self.assertNotIn("parseInt(map.hour)", hours)
        self.assertNotIn("parseInt(map.minute)", hours)
        self.assertNotIn("parseFloat", site_js)
        self.assertNotIn("Number.parseInt", site_js)
        self.assertNotIn("Number(map.hour)", hours)
        self.assertNotIn("Number(map.minute)", hours)

    def test_workflow_triggers_have_no_path_or_type_filters(self):
        pr_safety = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "on:\n  pull_request:\n  workflow_dispatch:",
            pr_safety,
        )
        self.assertIn(
            "on:\n  schedule:\n    - cron: '17 13 * * *'",
            WATCHDOG,
        )
        self.assertIn("workflow_dispatch: {}", WATCHDOG)
        for path_name, text in (
            ("watchdog.yml", WATCHDOG),
            ("pr-safety.yml", pr_safety),
        ):
            for banned in (
                "types:",
                "paths:",
                "paths-ignore:",
                "branches:",
                "branches-ignore:",
                "tags:",
                "tag-name:",
            ):
                self.assertNotIn(banned, text, f"{path_name} {banned}")

    def test_watchdog_gh_verbs_are_issue_three_times(self):
        self.assertEqual(
            re.findall(r"\bgh (\S+)", WATCHDOG),
            ["issue", "issue", "issue"],
        )
        self.assertEqual(WATCHDOG.count("gh issue list"), 1)
        self.assertEqual(WATCHDOG.count("gh issue comment"), 1)
        self.assertEqual(WATCHDOG.count("gh issue create"), 1)
        self.assertNotIn("gh api", WATCHDOG)
        self.assertNotIn("gh pr ", WATCHDOG)
        self.assertNotIn("gh workflow", WATCHDOG)
        self.assertNotIn("gh secret", WATCHDOG)
        self.assertNotIn("gh run", WATCHDOG)
        self.assertNotIn("gh auth", WATCHDOG)

    def test_hours_modulo_ops_are_clock_wrap_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(
            re.findall(r"[\w)] % (\d+)", hours),
            ["24", "12", "7"],
        )
        self.assertIn("(parseInt(map.hour, 10) % 24)", hours)
        self.assertIn("var h = hour24 % 12;", hours)
        self.assertIn("var d = (now.day + i) % 7;", hours)
        self.assertEqual(re.findall(r"[\w)] % (\d+)", reveal), [])
        self.assertEqual(re.findall(r"[\w)] % (\d+)", nav), [])
        self.assertNotIn("% 10", hours)
        self.assertNotIn("% 100", hours)
        self.assertNotIn("% 60", hours)

    def test_workflow_expressions_are_token_and_base_ref_only(self):
        pr_safety = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertEqual(
            re.findall(r"\$\{\{\s*([^}]+?)\s*\}\}", WATCHDOG),
            ["github.token"],
        )
        self.assertEqual(
            re.findall(r"\$\{\{\s*([^}]+?)\s*\}\}", pr_safety),
            ["github.base_ref"],
        )
        for path_name, text in (
            ("watchdog.yml", WATCHDOG),
            ("pr-safety.yml", pr_safety),
        ):
            for banned in (
                "github.event",
                "GITHUB_EVENT_PATH",
                "secrets.",
                "github.head_ref",
                "github.ref",
                "github.actor",
                "github.sha",
            ):
                self.assertNotIn(banned, text, f"{path_name} {banned}")

    def test_site_classlist_methods_are_isolated_per_iife(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(re.findall(r"classList\.(\w+)", hours), ["remove", "add"])
        self.assertEqual(re.findall(r"classList\.(\w+)", reveal), ["add", "add"])
        self.assertEqual(re.findall(r"classList\.(\w+)", nav), ["toggle"])
        self.assertIn('el.classList.remove("is-open", "is-closed")', hours)
        self.assertIn('e.classList.add("in")', reveal)
        self.assertIn('bar.classList.toggle("is-open")', nav)
        self.assertNotIn("classList.replace", site_js)
        self.assertNotIn("classList.contains", site_js)
        self.assertNotIn("className =", site_js)

    def test_hours_minute_math_is_times_sixty_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(re.findall(r"\* (\d+)", hours), ["60"] * 5)
        self.assertEqual(re.findall(r"\* (\d+)", reveal), ["70"])
        self.assertEqual(re.findall(r"\* (\d+)", nav), [])
        self.assertIn("(parseInt(map.hour, 10) % 24) * 60", hours)
        self.assertIn("today[0] * 60", hours)
        self.assertIn("today[1] * 60", hours)
        self.assertIn('Math.min(group, 6) * 70 + "ms"', reveal)
        self.assertNotIn("* 1000", site_js)
        self.assertNotIn("* 24", site_js)

    def test_hours_iife_toplevel_vars_are_schedule_tables_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(re.findall(r"^  var (\w+)", hours, re.M), ["HOURS", "DAY_NAMES"])
        self.assertEqual(re.findall(r"^  var (\w+)", reveal, re.M), ["els", "io"])
        self.assertEqual(re.findall(r"^  var (\w+)", nav, re.M), ["bar", "btn"])
        self.assertNotIn("var PRICE", site_js)
        self.assertNotIn("var MENU", site_js)
        self.assertNotIn("var TOKEN", site_js)
        self.assertNotIn("var ORDER", site_js)

    def test_reveal_observer_option_keys_are_threshold_and_root_margin(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        _, reveal, _ = re.findall(r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S)
        opts = re.findall(r"\}, \{ ([^}]+) \}\)", reveal)
        self.assertEqual(
            opts,
            ['threshold: 0.14, rootMargin: "0px 0px -8% 0px"'],
        )
        self.assertEqual(
            re.findall(r"(\w+):", opts[0]),
            ["threshold", "rootMargin"],
        )
        self.assertNotIn("root:", reveal)
        self.assertNotIn("delay:", reveal)
        self.assertNotIn("trackVisibility", reveal)
        self.assertNotIn("rootMargin: \"1000px\"", reveal)

    def test_hours_comparisons_are_clock_window_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(
            re.findall(r"(>=|<=|===|!==|==|!=|(?<![<>=!])<(?![<>=])|(?<![<>=!])>(?![<>=]))", hours),
            [">=", "===", "<", "<=", "===", ">=", "<", "<="],
        )
        self.assertIn("var ampm = hour24 >= 12 ? \"pm\" : \"am\";", hours)
        self.assertIn("if (h === 0) h = 12;", hours)
        self.assertIn("now.minutes < today[0] * 60", hours)
        self.assertIn("for (var i = 1; i <= 7; i++)", hours)
        self.assertIn("i === 1 ? \"tomorrow\"", hours)
        self.assertIn(
            "now.minutes >= today[0] * 60 && now.minutes < today[1] * 60",
            hours,
        )
        self.assertIn("if (minsLeft <= 60)", hours)
        self.assertEqual(
            re.findall(r"(>=|<=|===|!==|==|!=|(?<![<>=!])<(?![<>=])|(?<![<>=!])>(?![<>=]))", reveal),
            [],
        )
        self.assertEqual(
            re.findall(r"(>=|<=|===|!==|==|!=|(?<![<>=!])<(?![<>=])|(?<![<>=!])>(?![<>=]))", nav),
            [],
        )
        self.assertNotIn("now.minutes <= today[1]", hours)
        self.assertNotIn("minsLeft < 0", hours)
        self.assertNotIn("==", hours.replace("===", "").replace("!==", ""))

    def test_hours_ternaries_are_clock_copy_and_open_class(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(hours.count(" ? "), 3)
        self.assertEqual(reveal.count(" ? "), 1)
        self.assertEqual(nav.count(" ? "), 1)
        self.assertIn('hour24 >= 12 ? "pm" : "am"', hours)
        self.assertIn('i === 1 ? "tomorrow" : DAY_NAMES[d]', hours)
        self.assertIn('s.open ? "is-open" : "is-closed"', hours)
        self.assertIn(
            "el.parentElement ? Array.prototype.indexOf.call(el.parentElement.children, el) : 0",
            reveal,
        )
        self.assertIn('open ? "true" : "false"', nav)
        self.assertNotIn('s.open ? "is-closed"', hours)
        self.assertNotIn('hour24 >= 12 ? "am"', hours)
        self.assertNotIn('i === 1 ? DAY_NAMES', hours)

    def test_hours_logical_and_requires_a_todays_window(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(hours.count("&&"), 3)
        self.assertEqual(reveal.count("&&"), 0)
        self.assertEqual(nav.count("&&"), 0)
        self.assertIn(
            'if (today && now.minutes < today[0] * 60) return "today " + fmtTime(today[0]);',
            hours,
        )
        self.assertIn(
            "if (today && now.minutes >= today[0] * 60 && now.minutes < today[1] * 60)",
            hours,
        )
        self.assertNotIn("today ||", hours)
        self.assertNotIn("HOURS[now.day] ||", hours)
        self.assertNotIn("&& true", hours)
        self.assertNotIn("|| [11, 21]", hours)

    def test_site_logical_or_is_fail_open_and_nav_guard_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(hours.count("||"), 0)
        self.assertEqual(reveal.count("||"), 1)
        self.assertEqual(nav.count("||"), 1)
        self.assertIn(
            'if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches)',
            reveal,
        )
        self.assertIn("if (!bar || !btn) return;", nav)
        self.assertNotIn("today ||", hours)
        self.assertNotIn("s.open ||", hours)
        self.assertNotIn("|| true", site_js)
        self.assertNotIn("|| false", site_js)
        self.assertNotIn("|| []", site_js)

    def test_hours_plus_ops_are_minutes_and_status_copy(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(len(re.findall(r" \+ ", hours)), 9)
        self.assertEqual(re.findall(r" \+ ", reveal), [" + "])
        self.assertEqual(re.findall(r" \+ ", nav), [])
        self.assertIn(
            "minutes: (parseInt(map.hour, 10) % 24) * 60 + parseInt(map.minute, 10)",
            hours,
        )
        self.assertIn("return h + ampm;", hours)
        self.assertIn('return "today " + fmtTime(today[0]);', hours)
        self.assertIn("var d = (now.day + i) % 7;", hours)
        self.assertIn('return label + " " + fmtTime(HOURS[d][0]);', hours)
        self.assertIn('"Open now · closes " + fmtTime(today[1])', hours)
        self.assertIn('"Open now · until " + fmtTime(today[1])', hours)
        self.assertIn('"Closed — opens " + nextOpening(now)', hours)
        self.assertIn('Math.min(group, 6) * 70 + "ms"', reveal)
        self.assertEqual(hours.count(" - "), 1)
        self.assertIn("var minsLeft = today[1] * 60 - now.minutes;", hours)
        self.assertNotIn("now.minutes - today", hours)
        self.assertNotIn("+ price", site_js)
        self.assertEqual(site_js.count("++"), 1)
        self.assertIn("i++)", hours)
        self.assertNotIn("++now", site_js)
        self.assertNotIn("minutes++", site_js)

    def test_hours_for_loop_is_week_search_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(
            re.findall(r"for \([^)]*\)", hours),
            ["for (var i = 1; i <= 7; i++)"],
        )
        self.assertEqual(re.findall(r"for \([^)]*\)", reveal), [])
        self.assertEqual(re.findall(r"for \([^)]*\)", nav), [])
        self.assertIn("for (var i = 1; i <= 7; i++) {", hours)
        self.assertIn("var d = (now.day + i) % 7;", hours)
        self.assertIn("if (HOURS[d]) {", hours)
        self.assertNotIn("for (var i = 0;", hours)
        self.assertNotIn("i < 7", hours)
        self.assertNotIn("i < 6", hours)
        self.assertNotIn("while (", site_js)
        self.assertNotIn("do {", site_js)

    def test_watchdog_shell_commands_are_the_read_only_set(self):
        run_script = WATCHDOG.split("run: |", 1)[1]
        self.assertEqual(
            re.findall(
                r"\b(curl|wget|nc|ncat|ssh|scp|eval|python3|gh|grep|git|pip|npm|node|bash)\b",
                run_script,
            ),
            [
                "curl",
                "grep",
                "python3",
                "grep",
                "grep",
                "grep",
                "grep",
                "grep",
                "gh",
                "gh",
                "gh",
            ],
        )
        self.assertIn(
            'code=$(curl -s -o /tmp/p.html -w "%{http_code}" -L "$SITE" || echo 000)',
            run_script,
        )
        self.assertIn(
            'python3 -c "import socket,sys; socket.gethostbyname(\'$DOMAIN\')"',
            run_script,
        )
        self.assertNotIn("wget", WATCHDOG)
        self.assertNotIn("curl -X", WATCHDOG)
        self.assertNotIn("eval ", WATCHDOG)
        self.assertNotIn("source ", WATCHDOG)
        self.assertNotIn("$(curl", WATCHDOG.replace('code=$(curl', ""))

    def test_public_markup_has_no_inline_event_handlers(self):
        pages = {
            "index.html": HTML,
            "menu.html": (ROOT / "menu.html").read_text(encoding="utf-8"),
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            self.assertIsNone(
                re.search(r"<[^>]*\son[A-Za-z]+\s*=", html),
                f"{name} has an inline event handler",
            )
            self.assertNotIn("javascript:", html.lower(), name)
            self.assertNotIn("vbscript:", html.lower(), name)
            self.assertNotIn("data:text/html", html.lower(), name)
            self.assertNotIn("srcdoc=", html.lower(), name)

    def test_site_in_operator_is_intersection_observer_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(re.findall(r" in ", hours), [])
        self.assertEqual(re.findall(r" in ", reveal), [" in "])
        self.assertEqual(re.findall(r" in ", nav), [])
        self.assertIn(
            'if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches)',
            reveal,
        )
        self.assertNotIn('"PaymentRequest" in window', site_js)
        self.assertNotIn('"localStorage" in window', site_js)
        self.assertNotIn('"fetch" in window', site_js)
        self.assertNotIn(" in document", site_js)
        self.assertNotIn(" in el", site_js)

    def test_site_has_no_bitwise_void_typeof_or_delete(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        no_logic = site_js.replace("&&", "").replace("||", "")
        self.assertNotIn("typeof ", site_js)
        self.assertNotIn("instanceof", site_js)
        self.assertNotIn("void ", site_js)
        self.assertNotIn("delete ", site_js)
        self.assertNotIn("<<", site_js)
        self.assertNotIn(">>", site_js)
        self.assertNotIn("&", no_logic)
        self.assertNotIn("|", no_logic)
        self.assertNotIn("^", no_logic)
        self.assertNotIn("~", no_logic)
        self.assertEqual(hours.count("&&"), 3)
        self.assertEqual(reveal.count("||"), 1)
        self.assertEqual(nav.count("||"), 1)

    def test_hours_status_copy_literals_are_the_fail_closed_set(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertIn('return "today " + fmtTime(today[0]);', hours)
        self.assertIn('i === 1 ? "tomorrow" : DAY_NAMES[d]', hours)
        self.assertIn('return "soon";', hours)
        self.assertIn(
            'if (minsLeft <= 60) return { open: true, text: "Open now · closes " + fmtTime(today[1]) };',
            hours,
        )
        self.assertIn(
            'return { open: true, text: "Open now · until " + fmtTime(today[1]) };',
            hours,
        )
        self.assertIn(
            'return { open: false, text: "Closed — opens " + nextOpening(now) };',
            hours,
        )
        self.assertNotIn("Order now", hours)
        self.assertNotIn("Ready in", hours)
        self.assertNotIn("Checkout", hours)
        self.assertNotIn("Open 24", hours)
        self.assertNotIn("always open", hours.lower())
        self.assertNotIn("Open now", reveal)
        self.assertNotIn("Closed —", nav)

    def test_reveal_indexof_is_parent_children_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(site_js.count("Array.prototype"), 1)
        self.assertEqual(reveal.count("indexOf"), 1)
        self.assertEqual(hours.count("indexOf"), 0)
        self.assertEqual(nav.count("indexOf"), 0)
        self.assertIn(
            "var group = el.parentElement ? Array.prototype.indexOf.call(el.parentElement.children, el) : 0;",
            reveal,
        )
        self.assertNotIn("Array.from", site_js)
        self.assertNotIn("Array.isArray", site_js)
        self.assertNotIn("indexOf.call(document", site_js)
        self.assertNotIn("indexOf(hash", site_js)
        self.assertNotIn(".includes(", site_js)

    def test_site_math_is_stagger_min_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(re.findall(r"Math\.(\w+)", site_js), ["min"])
        self.assertIn('el.style.transitionDelay = Math.min(group, 6) * 70 + "ms";', reveal)
        self.assertEqual(re.findall(r"Math\.", hours), [])
        self.assertEqual(re.findall(r"Math\.", nav), [])
        self.assertNotIn("Math.max", site_js)
        self.assertNotIn("Math.random", site_js)
        self.assertNotIn("Math.floor", site_js)
        self.assertNotIn("Math.round", site_js)
        self.assertNotIn("Math.min(group, 12)", site_js)
        self.assertNotIn("* 1000", site_js)

    def test_site_has_no_template_literals_arrows_or_modules(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertNotIn("`", site_js)
        self.assertNotIn("=>", site_js)
        self.assertNotIn("${", site_js)
        for banned in (
            "let ",
            "const ",
            "class ",
            "async ",
            "await ",
            "import ",
            "export ",
            "yield ",
            "eval(",
            "Function(",
            "with (",
        ):
            self.assertNotIn(banned, site_js, banned)
        self.assertEqual(site_js.count("(function () {"), 3)
        self.assertNotIn("fetch(", site_js)

    def test_site_has_no_try_catch_throw_or_debugger(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        for blob, name in ((hours, "hours"), (reveal, "reveal"), (nav, "nav")):
            self.assertNotIn("try {", blob, name)
            self.assertNotIn("try{", blob, name)
            self.assertNotIn("catch (", blob, name)
            self.assertNotIn("catch(", blob, name)
            self.assertNotIn("throw ", blob, name)
            self.assertNotIn("debugger", blob, name)
        self.assertIn("if (!bar || !btn) return;", nav)
        self.assertIn(
            'if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches)',
            reveal,
        )
        self.assertNotIn("catch (e) {", site_js)
        self.assertNotIn("finally {", site_js)

    def test_site_has_no_this_arguments_or_prototype_writes(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        self.assertNotIn("this.", site_js)
        self.assertNotIn("this[", site_js)
        self.assertNotIn("arguments", site_js)
        self.assertNotIn("__proto__", site_js)
        self.assertNotIn("prototype =", site_js)
        self.assertNotIn("Object.setPrototypeOf", site_js)
        self.assertNotIn("Object.assign", site_js)
        self.assertNotIn("Object.defineProperty", site_js)
        self.assertNotIn("Reflect.", site_js)
        self.assertNotIn("Proxy(", site_js)
        self.assertIn(
            "Array.prototype.indexOf.call(el.parentElement.children, el)",
            site_js,
        )
        self.assertEqual(site_js.count("prototype"), 1)

    def test_site_has_no_user_string_parsers(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertNotIn(".replace(", site_js)
        self.assertNotIn(".split(", site_js)
        self.assertNotIn(".slice(", site_js)
        self.assertNotIn(".substring(", site_js)
        self.assertNotIn(".substr(", site_js)
        self.assertNotIn(".match(", site_js)
        self.assertNotIn(".search(", site_js)
        self.assertNotIn("JSON.parse", site_js)
        self.assertNotIn("JSON.stringify", site_js)
        self.assertEqual(site_js.count("matchMedia"), 1)
        self.assertEqual(reveal.count(".matches"), 1)
        self.assertNotIn("matchMedia", hours)
        self.assertNotIn("matchMedia", nav)
        self.assertIn(
            'window.matchMedia("(prefers-reduced-motion: reduce)").matches',
            reveal,
        )

    def test_hours_returns_are_clock_copy_and_status_only(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        hours, reveal, nav = re.findall(
            r"\(function \(\) \{.*?\}\)\(\);", site_js, re.S
        )
        self.assertEqual(hours.count("return "), 8)
        self.assertEqual(reveal.count("return;"), 2)
        self.assertEqual(nav.count("return;"), 1)
        self.assertIn("return h + ampm;", hours)
        self.assertIn('return "today " + fmtTime(today[0]);', hours)
        self.assertIn('return label + " " + fmtTime(HOURS[d][0]);', hours)
        self.assertIn('return "soon";', hours)
        self.assertIn(
            'return { open: true, text: "Open now · closes " + fmtTime(today[1]) };',
            hours,
        )
        self.assertIn(
            'return { open: true, text: "Open now · until " + fmtTime(today[1]) };',
            hours,
        )
        self.assertIn(
            'return { open: false, text: "Closed — opens " + nextOpening(now) };',
            hours,
        )
        self.assertIn("day: wdMap[map.weekday],", hours)
        self.assertNotIn('return { open: true, text: "Closed', hours)
        self.assertNotIn("return { open: true, text: \"Order", hours)
        self.assertNotIn("return fetch", hours)
        self.assertNotIn("return location", hours)
        self.assertEqual(re.findall(r"return;", reveal), ["return;", "return;"])
        self.assertEqual(re.findall(r"return;", nav), ["return;"])
        self.assertNotIn("return false;", hours)

    def test_css_content_is_empty_decorative_only(self):
        self.assertEqual(
            re.findall(r"(?<![-\w])content:\s*([^;]+);", CSS),
            ['""'] * 7,
        )
        lower = CSS.lower()
        self.assertNotIn("attr(", lower)
        self.assertNotIn("@font-face", lower)
        self.assertNotIn("content: url", lower)
        self.assertNotIn("content:attr", lower)
        self.assertNotIn("content: counter", lower)
        self.assertNotIn("content: var", lower)
        self.assertNotIn("url(", lower)


if __name__ == "__main__":
    unittest.main()



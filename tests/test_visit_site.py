import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
INDEX = (ROOT / "index.html").read_text(encoding="utf-8")
MENU = (ROOT / "menu.html").read_text(encoding="utf-8")
DATA = (ROOT / "js" / "menu-data.js").read_text(encoding="utf-8")
MENU_JS = (ROOT / "js" / "menu.js").read_text(encoding="utf-8")
PAGES = INDEX + "\n" + MENU


class VisitOnlySiteTests(unittest.TestCase):
    def test_locked_phone_and_address(self):
        self.assertIn("(905) 633-8388", INDEX)
        self.assertIn("tel:+19056338388", INDEX)
        self.assertIn("2405 Fairview St, Unit 3", INDEX)
        self.assertIn("Burlington", INDEX)

    def test_monday_closed(self):
        self.assertRegex(INDEX, r"Closed Mon")
        self.assertIn("Closed Mondays", MENU)

    def test_native_menu_exists(self):
        self.assertIn("menu.html", INDEX)
        self.assertIn("P9", DATA)
        self.assertIn("Dear Saigon Pho", DATA)
        self.assertIn("SP1", DATA)
        self.assertIn("Dear Saigon Platter", DATA)
        self.assertIn("id=\"menuApp\"", MENU)

    def test_menu_search_and_vegetarian_filter(self):
        self.assertIn('id="menuSearch"', MENU)
        self.assertIn('id="vegFilter"', MENU)
        self.assertIn('id="menuChips"', MENU)
        self.assertGreaterEqual(DATA.count('"veg"'), 6)
        self.assertIn("Tofu Fresh Rolls", DATA)
        self.assertIn("Tofu Pad Thai", DATA)

    def test_no_transactional_checkout(self):
        blob = PAGES.lower()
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

    def test_no_published_prices(self):
        self.assertIsNone(re.search(r"\$\d", PAGES))
        self.assertIsNone(re.search(r"\$\d", DATA))

    def test_call_and_directions_actions(self):
        self.assertIn("tel:+19056338388", MENU)
        self.assertIn("maps.google.com", INDEX)
        self.assertIn("Get directions", INDEX)

    def test_pdf_still_available_from_menu(self):
        self.assertIn("dear-saigon-menu.pdf", MENU)

    def test_mapped_photos_only_reference_local_assets(self):
        for match in re.findall(r'photo:\s*"([^"]+)"', DATA):
            self.assertTrue(match.startswith("assets/"))
            self.assertTrue((ROOT / match).exists(), match)

    def test_skip_link_and_focus_styles(self):
        self.assertIn('class="skip"', INDEX)
        css = (ROOT / "css" / "site.css").read_text(encoding="utf-8")
        self.assertIn(":focus-visible", css)
        self.assertIn("prefers-reduced-motion", css)

    def test_menu_item_codes_are_unique_and_tags_are_scoped(self):
        codes = re.findall(r'code:\s*"([^"]+)"', DATA)
        self.assertGreaterEqual(len(codes), 40)
        duplicates = [code for code in codes if codes.count(code) > 1]
        self.assertEqual(duplicates, [], f"duplicate menu codes: {duplicates}")
        for raw in re.findall(r"tags:\s*\[([^\]]*)\]", DATA):
            tags = [part.strip().strip('\"') for part in raw.split(",") if part.strip()]
            for tag in tags:
                self.assertIn(tag, {"veg", "spicy"}, tag)

    def test_menu_renderer_escapes_dynamic_html(self):
        self.assertIn("function esc(s)", MENU_JS)
        self.assertIn('"&": "&amp;"', MENU_JS)
        self.assertIn('"<": "&lt;"', MENU_JS)
        self.assertIn('">": "&gt;"', MENU_JS)
        self.assertIn("'\"': \"&quot;\"", MENU_JS)
        self.assertIn("\"'\": \"&#39;\"", MENU_JS)
        for field in (
            "esc(item.photo)",
            "esc(item.name)",
            "esc(item.code)",
            "esc(item.note)",
            "esc(cat.id)",
            "esc(cat.label)",
        ):
            self.assertIn(field, MENU_JS, field)
        self.assertIn("root.innerHTML = html", MENU_JS)
        self.assertNotIn("eval(", MENU_JS)
        self.assertNotIn("fetch(", MENU_JS)
        self.assertNotIn("XMLHttpRequest", MENU_JS)
        self.assertNotIn("document.write", MENU_JS)

    def test_menu_external_destinations_are_allowlisted(self):
        hrefs = re.findall(r'<a\b[^>]*href="([^"]+)"', MENU)
        allowed = (
            "index.html",
            "menu.html",
            "dear-saigon-menu.pdf",
            "tel:+19056338388",
            "https://www.google.com/maps/dir/?api=1&destination=Dear+Saigon+",
        )
        self.assertGreaterEqual(len(hrefs), 6)
        for href in hrefs:
            if href.startswith("#"):
                self.assertEqual(href, "#main", href)
                continue
            self.assertTrue(
                href.startswith(allowed),
                f"unapproved menu destination: {href!r}",
            )

    def test_menu_scripts_are_local_only(self):
        self.assertEqual(
            re.findall(r'<script[^>]+src="([^"]+)"', MENU),
            ["js/menu-data.js", "js/menu.js", "js/site.js"],
        )
        self.assertNotIn("<form", MENU.lower())
        self.assertIn("This page does not take payments", MENU)

    def test_unpublished_promo_assets_are_not_linked(self):
        phone = (ROOT / "phone-ai.html").read_text(encoding="utf-8")
        public = INDEX + "\n" + MENU + "\n" + phone
        for banned in ("ig/", "loyalty.png", "launch-promo.png"):
            self.assertNotIn(banned, public, banned)

    def test_menu_category_chips_match_data(self):
        chips = re.findall(r'data-cat="([^"]+)"', MENU)
        categories = re.findall(r'^\s*id:\s*"([^"]+)"', DATA, re.M)
        self.assertEqual(chips[0], "all")
        self.assertEqual(chips[1:], categories)
        self.assertGreaterEqual(len(categories), 8)

    def test_menu_data_has_no_checkout_fields(self):
        self.assertNotIn("price:", DATA)
        self.assertNotIn("href:", DATA)
        self.assertNotIn("http://", DATA)
        self.assertNotIn("https://", DATA)
        for banned in ("stripe", "clover.com", "checkout", "doordash"):
            self.assertNotIn(banned, DATA.lower(), banned)

    def test_menu_skip_link_targets_main(self):
        self.assertIn('class="skip"', MENU)
        self.assertIn('href="#main"', MENU)
        self.assertIn('id="main"', MENU)

    def test_menu_allergen_disclaimer_is_present(self):
        self.assertIn("Ask staff about allergens", MENU)
        self.assertIn("not a full ingredient list", MENU)
        self.assertIn("staff confirm availability", MENU)

    def test_menu_search_uses_code_name_and_note(self):
        self.assertIn(
            'item.code + " " + item.name + " " + (item.note || "")',
            MENU_JS,
        )
        self.assertIn("hay.indexOf(state.q) !== -1", MENU_JS)
        self.assertIn('state.q = search.value.trim().toLowerCase()', MENU_JS)

    def test_menu_hash_only_selects_known_category_ids(self):
        self.assertIn(
            "cats.some(function (c) { return c.id === hash; })",
            MENU_JS,
        )
        self.assertIn("state.cat = hash", MENU_JS)

    def test_menu_empty_state_is_non_transactional(self):
        self.assertIn("No dishes match that search", MENU_JS)
        self.assertIn("call us and we will help you choose", MENU_JS)
        blob = MENU_JS.lower()
        for banned in ("stripe", "checkout", "add to cart", "order online"):
            self.assertNotIn(banned, blob, banned)

    def test_menu_renderer_does_not_read_price_or_href_fields(self):
        self.assertNotIn("item.price", MENU_JS)
        self.assertNotIn("item.href", MENU_JS)
        self.assertNotIn("cat.href", MENU_JS)
        self.assertNotIn("window.location.assign", MENU_JS)
        self.assertNotIn("window.open", MENU_JS)

    def test_menu_items_are_well_formed(self):
        items = re.findall(
            r'\{ code:\s*"([^"]+)",\s*name:\s*"([^"]+)"',
            DATA,
        )
        self.assertGreaterEqual(len(items), 40)
        self.assertEqual(len({code for code, _ in items}), len(items))
        for code, name in items:
            self.assertTrue(code, "empty menu code")
            self.assertTrue(name, "empty menu name")
            self.assertIsNone(re.search(r"\$\d", name), name)

    def test_menu_items_all_have_scoped_tags_arrays(self):
        codes = re.findall(r'code:\s*"([^"]+)"', DATA)
        tags_arrays = re.findall(r"tags:\s*\[", DATA)
        self.assertEqual(len(codes), len(tags_arrays))
        self.assertGreaterEqual(len(codes), 40)

    def test_menu_veg_filter_uses_veg_tag(self):
        self.assertIn(
            'if (state.veg && item.tags.indexOf("veg") === -1) return false;',
            MENU_JS,
        )
        self.assertIn("state.veg = !state.veg", MENU_JS)
        self.assertIn(
            'veg.setAttribute("aria-pressed", state.veg ? "true" : "false")',
            MENU_JS,
        )
        self.assertIn('e.target.closest("[data-cat]")', MENU_JS)
        self.assertIn('state.cat = btn.getAttribute("data-cat")', MENU_JS)
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)

    def test_menu_category_ids_are_safe_and_unique(self):
        categories = re.findall(r'^\s*id:\s*"([^"]+)"', DATA, re.M)
        self.assertGreaterEqual(len(categories), 8)
        self.assertEqual(len(categories), len(set(categories)))
        for cat_id in categories:
            self.assertRegex(cat_id, r"^[a-z]+$", cat_id)

    def test_menu_item_codes_are_html_id_safe(self):
        codes = re.findall(r'code:\s*"([^"]+)"', DATA)
        self.assertIn("item.code.toLowerCase()", MENU_JS)
        for code in codes:
            self.assertRegex(code, r"^[A-Z][A-Z0-9]*\d+$", code)

    def test_printable_menu_pdf_exists(self):
        self.assertTrue((ROOT / "dear-saigon-menu.pdf").is_file())
        self.assertIn('href="dear-saigon-menu.pdf"', MENU)
        self.assertIsNone(
            re.search(
                r"""href=["']https?://[^"']*dear-saigon-menu\.pdf""",
                MENU,
            )
        )

    def test_menu_photos_are_same_origin_webp(self):
        photos = re.findall(r'photo:\s*"([^"]+)"', DATA)
        self.assertGreaterEqual(len(photos), 10)
        for path in photos:
            self.assertRegex(path, r"^assets/[a-z0-9./-]+\.webp$", path)
            self.assertNotIn("..", path)
            self.assertTrue((ROOT / path).is_file(), path)

    def test_menu_hash_is_not_interpolated_into_html(self):
        self.assertNotIn("+ hash", MENU_JS)
        self.assertNotIn("hash +", MENU_JS)
        self.assertNotIn("${hash}", MENU_JS)
        self.assertNotIn("esc(hash)", MENU_JS)
        self.assertIn("state.cat = hash", MENU_JS)
        self.assertIn("c.id === hash", MENU_JS)

    def test_menu_controls_are_non_submitting_buttons(self):
        self.assertIn('<button class="nav-toggle" type="button"', MENU)
        self.assertIn('<button type="button" class="chip" id="vegFilter"', MENU)
        self.assertIn('id="menuSearch" class="menu-search" type="search"', MENU)
        self.assertNotIn("formaction", MENU.lower())
        self.assertNotIn('type="submit"', MENU.lower())
        chip_buttons = re.findall(r"<button\b[^>]*data-cat=", MENU)
        self.assertGreaterEqual(len(chip_buttons), 9)
        for tag in chip_buttons:
            self.assertIn('type="button"', tag)

    def test_watchdog_domain_is_not_an_order_destination(self):
        watchdog = (ROOT / ".github" / "workflows" / "watchdog.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn('DOMAIN="dearsaigonburlington.com"', watchdog)
        self.assertIsNone(
            re.search(
                r'DOMAIN="[^"]*(stripe|clover|doordash|ubereats|skipthedishes)',
                watchdog,
                re.I,
            )
        )

    def test_menu_tag_labels_are_hardcoded_not_interpolated(self):
        self.assertIn(
            '<span class="tag tag-veg">Vegetarian</span>',
            MENU_JS,
        )
        self.assertIn(
            '<span class="tag tag-spicy">Spicy</span>',
            MENU_JS,
        )
        self.assertNotIn("esc(item.tags", MENU_JS)
        self.assertNotIn("item.tags.join", MENU_JS)
        self.assertNotIn("item.tags.map", MENU_JS)
        self.assertIn('item.tags.indexOf("veg")', MENU_JS)
        self.assertIn('item.tags.indexOf("spicy")', MENU_JS)

    def test_menu_text_fields_have_no_urls_or_prices(self):
        notes = re.findall(r'note:\s*"([^"]*)"', DATA)
        names = re.findall(r'name:\s*"([^"]*)"', DATA)
        self.assertGreaterEqual(len(notes), 20)
        self.assertGreaterEqual(len(names), 40)
        for text in notes + names:
            self.assertIsNone(re.search(r"\$\s*\d", text), text)
            lower = text.lower()
            self.assertNotIn("http://", lower, text)
            self.assertNotIn("https://", lower, text)
            self.assertNotIn("tel:", lower, text)

    def test_menu_app_starts_empty(self):
        match = re.search(r'<div id="menuApp">(.*?)</div>', MENU, re.DOTALL)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1).strip(), "")

    def test_homepage_nav_toggle_is_a_non_submitting_button(self):
        self.assertIn(
            '<button class="nav-toggle" type="button" aria-expanded="false"',
            INDEX,
        )
        self.assertNotIn('type="submit"', INDEX.lower())
        self.assertNotIn("formaction", INDEX.lower())
        self.assertNotIn("<form", INDEX.lower())

    def test_menu_search_query_is_not_interpolated_into_html(self):
        self.assertIn("state.q = search.value.trim().toLowerCase()", MENU_JS)
        self.assertIn("hay.indexOf(state.q) !== -1", MENU_JS)
        self.assertNotIn("+ state.q", MENU_JS)
        self.assertNotIn("state.q +", MENU_JS)
        self.assertNotIn("${state.q}", MENU_JS)
        self.assertNotIn("esc(state.q)", MENU_JS)
        self.assertNotIn("search.value +", MENU_JS)
        self.assertNotIn("+ search.value", MENU_JS)

    def test_menu_data_is_inline_not_fetched(self):
        self.assertTrue(DATA.lstrip().startswith("window.DEAR_SAIGON_MENU = ["))
        self.assertTrue(DATA.rstrip().endswith("];"))
        for banned in (
            "fetch(",
            "XMLHttpRequest",
            "import ",
            "require(",
            "new Function",
            "eval(",
        ):
            self.assertNotIn(banned, DATA, banned)

    def test_menu_and_concept_pages_have_no_json_ld(self):
        phone = (ROOT / "phone-ai.html").read_text(encoding="utf-8")
        self.assertNotIn("application/ld+json", MENU)
        self.assertNotIn("application/ld+json", phone)
        self.assertNotIn("openingHoursSpecification", MENU)
        self.assertNotIn("hasOfferCatalog", MENU)

    def test_pr_safety_does_not_deploy_or_use_secrets(self):
        workflow = (ROOT / ".github" / "workflows" / "pr-safety.yml").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("vercel", workflow.lower())
        self.assertNotIn("gh release", workflow)
        self.assertNotIn("docker", workflow.lower())
        self.assertNotIn("permissions: write-all", workflow)
        self.assertIn("uses: actions/checkout@v7", workflow)

    def test_menu_item_fields_are_allowlisted(self):
        items = re.findall(r'\{[^{}]*\bcode:\s*"[^{}]*\}', DATA)
        self.assertGreaterEqual(len(items), 40)
        allowed = {"code", "name", "note", "tags", "photo"}
        for blob in items:
            keys = set(re.findall(r"(\w+)\s*:", blob))
            self.assertTrue(keys <= allowed, keys)
            self.assertIn("code", keys)
            self.assertIn("name", keys)
            self.assertIn("tags", keys)
            for banned in (
                "price:",
                "href:",
                "url:",
                "src:",
                "onclick:",
                "html:",
                "sku:",
                "gtin:",
                "offers:",
                "__proto__:",
                "constructor:",
            ):
                self.assertNotIn(banned, blob, banned)
        categories = re.findall(
            r'id:\s*"[^"]+",\s*label:\s*"[^"]+",\s*items:',
            DATA,
        )
        self.assertGreaterEqual(len(categories), 8)

    def test_runtime_js_does_not_read_query_strings(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        for blob in (MENU_JS, site_js, DATA):
            for banned in (
                "location.search",
                "URLSearchParams",
                "document.URL",
                "window.name",
                "document.referrer",
                "decodeURIComponent",
                "location.searchParams",
            ):
                self.assertNotIn(banned, blob, banned)
        self.assertIn(
            'var hash = (location.hash || "").replace("#", "");',
            MENU_JS,
        )

    def test_runtime_js_does_not_create_script_nodes(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        for blob in (MENU_JS, site_js, DATA):
            for banned in (
                "createElement",
                "insertAdjacentHTML",
                "outerHTML",
                "document.write",
                "appendChild",
                "insertBefore",
            ):
                self.assertNotIn(banned, blob, banned)

    def test_menu_innerhtml_only_targets_menu_app(self):
        self.assertIn('var root = document.getElementById("menuApp");', MENU_JS)
        self.assertEqual(MENU_JS.count("innerHTML"), 1)
        self.assertIn("root.innerHTML = html;", MENU_JS)
        self.assertNotIn("document.body.innerHTML", MENU_JS)
        self.assertNotIn("document.documentElement.innerHTML", MENU_JS)
        self.assertNotIn("insertAdjacentHTML", MENU_JS)
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)

    def test_srcset_and_script_src_stay_same_origin(self):
        pages = {
            "index.html": INDEX,
            "menu.html": MENU,
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        srcset_found = 0
        for name, html in pages.items():
            for source in re.findall(r'\bsrcset="([^"]+)"', html):
                for candidate in source.split(","):
                    path = candidate.strip().split()[0]
                    srcset_found += 1
                    self.assertFalse(
                        path.startswith(("http://", "https://", "//", "data:")),
                        f"{name} remote srcset {path!r}",
                    )
                    self.assertTrue(path.startswith("assets/"), path)
                    self.assertNotIn("..", path)
                    self.assertTrue((ROOT / path).is_file(), path)
            for tag in re.findall(r"<script\b[^>]*>", html, re.I):
                src = re.search(r'\bsrc="([^"]+)"', tag, re.I)
                if src:
                    path = src.group(1)
                    self.assertTrue(
                        path.startswith("js/") and path.endswith(".js"),
                        f"{name} script src {path!r}",
                    )
                    self.assertNotIn("..", path)
                    self.assertNotIn("crossorigin", tag.lower())
                    self.assertNotIn('type="module"', tag.lower())
                    self.assertTrue((ROOT / path).is_file(), path)
                self.assertNotIn("importmap", tag.lower())
        self.assertGreaterEqual(srcset_found, 3)

    def test_public_pages_have_no_data_capture_inputs(self):
        pages = {
            "index.html": INDEX,
            "menu.html": MENU,
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            lower = html.lower()
            self.assertNotIn("<textarea", lower, name)
            self.assertNotIn("<select", lower, name)
            self.assertNotIn("contenteditable", lower, name)
            inputs = re.findall(r"<input\b[^>]*>", html, re.I)
            if name != "menu.html":
                self.assertEqual(inputs, [], name)
                continue
            self.assertEqual(len(inputs), 1, inputs)
            tag = inputs[0]
            self.assertIn('type="search"', tag)
            self.assertIn('autocomplete="off"', tag)
            self.assertIn('id="menuSearch"', tag)
            self.assertIsNone(re.search(r"\bname\s*=", tag, re.I), tag)
            self.assertNotIn("formaction", tag.lower())
            self.assertNotIn("formmethod", tag.lower())
            for banned in (
                'type="password"',
                'type="file"',
                'type="hidden"',
                'type="email"',
                'type="tel"',
                'type="url"',
                'type="number"',
            ):
                self.assertNotIn(banned, tag.lower(), banned)

    def test_runtime_js_does_not_mutate_location_or_opener(self):
        site_js = (ROOT / "js" / "site.js").read_text(encoding="utf-8")
        for blob in (MENU_JS, site_js, DATA):
            for banned in (
                "location.hash =",
                "location.hash+=",
                "document.domain",
                "window.opener",
                "document.cookie",
                "navigator.sendBeacon",
            ):
                self.assertNotIn(banned, blob, banned)
        self.assertIn(
            'var hash = (location.hash || "").replace("#", "");',
            MENU_JS,
        )

    def test_menu_category_labels_are_plain_text(self):
        labels = re.findall(r'^\s*label:\s*"([^"]+)"', DATA, re.M)
        self.assertGreaterEqual(len(labels), 8)
        for label in labels:
            self.assertRegex(label, r"^[A-Za-z0-9 &]+$", label)
            lower = label.lower()
            self.assertNotIn("<", label)
            self.assertNotIn("http", lower)
            self.assertNotIn("javascript:", lower)
            self.assertNotIn("tel:", lower)

    def test_watchdog_gh_cli_is_issues_only(self):
        watchdog = (ROOT / ".github" / "workflows" / "watchdog.yml").read_text(
            encoding="utf-8"
        )
        verbs = re.findall(r"\bgh\s+(\S+)", watchdog)
        self.assertEqual(set(verbs), {"issue"})
        self.assertIn("gh issue list", watchdog)
        self.assertIn("gh issue comment", watchdog)
        self.assertIn("gh issue create", watchdog)
        for banned in (
            "gh api",
            "gh workflow",
            "gh gist",
            "gh secret",
            "gh variable",
            "gh run",
            "gh auth",
            "gh pr ",
            "gh repo",
            "gh release",
        ):
            self.assertNotIn(banned, watchdog, banned)

    def test_public_pages_have_no_pwa_or_app_install_hooks(self):
        pages = {
            "index.html": INDEX,
            "menu.html": MENU,
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        for name, html in pages.items():
            lower = html.lower()
            for banned in (
                "apple-mobile-web-app-capable",
                "apple-mobile-web-app-title",
                "mobile-web-app-capable",
                "msapplication-tileimage",
                "msapplication-config",
                "msapplication-tilecolor",
                "service-worker",
                "navigator.serviceworker",
                "beforeinstallprompt",
            ):
                self.assertNotIn(banned, lower, f"{name} {banned}")

    def test_anchors_have_no_ping_or_download_exfil(self):
        pages = {
            "index.html": INDEX,
            "menu.html": MENU,
            "phone-ai.html": (ROOT / "phone-ai.html").read_text(encoding="utf-8"),
        }
        found = 0
        for name, html in pages.items():
            tags = re.findall(r"<a\b[^>]*>", html, re.I)
            self.assertGreaterEqual(len(tags), 3, name)
            for tag in tags:
                found += 1
                self.assertIsNone(
                    re.search(r"\bping\s*=", tag, re.I),
                    f"{name} ping attribute: {tag}",
                )
                self.assertIsNone(
                    re.search(r"\bdownload\s*=", tag, re.I),
                    f"{name} download attribute: {tag}",
                )
                self.assertIsNone(
                    re.search(r"\breferrerpolicy\s*=", tag, re.I),
                    f"{name} referrerpolicy override: {tag}",
                )
        self.assertGreaterEqual(found, 20)

    def test_menu_data_has_no_executable_javascript(self):
        self.assertTrue(
            DATA.lstrip().startswith("window.DEAR_SAIGON_MENU = ["),
            DATA[:80],
        )
        self.assertNotIn("function", DATA)
        self.assertNotIn("=>", DATA)
        self.assertNotIn("eval(", DATA)
        self.assertNotIn("new Function", DATA)
        self.assertNotIn("setTimeout", DATA)
        self.assertNotIn("setInterval", DATA)
        self.assertNotIn("document.", DATA)
        self.assertNotIn("window.location", DATA)

    def test_menu_state_cat_is_only_assigned_from_chips_or_known_hash(self):
        assigns = re.findall(r"state\.cat\s*=\s*([^;]+);", MENU_JS)
        self.assertEqual(
            [item.strip() for item in assigns],
            ['btn.getAttribute("data-cat")', "hash"],
        )
        self.assertIn(
            'cats.some(function (c) { return c.id === hash; })',
            MENU_JS,
        )
        self.assertIn('btn.getAttribute("data-cat")', MENU_JS)
        self.assertNotIn("state.cat = location", MENU_JS)
        self.assertNotIn("state.cat = search", MENU_JS)

    def test_state_q_is_only_assigned_from_search_input(self):
        self.assertIn('var state = { cat: "all", q: "", veg: false };', MENU_JS)
        assigns = re.findall(r"state\.q\s*=\s*([^;]+);", MENU_JS)
        self.assertEqual(
            [item.strip() for item in assigns],
            ["search.value.trim().toLowerCase()"],
        )
        self.assertIn(
            'search.addEventListener("input", function () {',
            MENU_JS,
        )
        self.assertNotIn("state.q = location", MENU_JS)
        self.assertNotIn("state.q = hash", MENU_JS)
        self.assertNotIn("state.q = decodeURI", MENU_JS)

    def test_state_veg_is_only_a_boolean_toggle(self):
        assigns = re.findall(r"state\.veg\s*=\s*([^;]+);", MENU_JS)
        self.assertEqual([item.strip() for item in assigns], ["!state.veg"])
        self.assertIn(
            'veg.setAttribute("aria-pressed", state.veg ? "true" : "false")',
            MENU_JS,
        )
        self.assertIn('veg.classList.toggle("is-on", state.veg)', MENU_JS)
        self.assertNotIn("state.veg = location", MENU_JS)
        self.assertNotIn("state.veg = search", MENU_JS)
        self.assertNotIn("state.veg = hash", MENU_JS)

    def test_menu_event_listeners_are_click_and_input_only(self):
        listeners = re.findall(r'\.addEventListener\("([^"]+)"', MENU_JS)
        self.assertEqual(listeners, ["click", "input", "click"])
        self.assertIn('chips.addEventListener("click"', MENU_JS)
        self.assertIn('search.addEventListener("input"', MENU_JS)
        self.assertIn('veg.addEventListener("click"', MENU_JS)
        for banned in (
            'addEventListener("submit"',
            'addEventListener("change"',
            'addEventListener("hashchange"',
            'addEventListener("message"',
            'addEventListener("storage"',
        ):
            self.assertNotIn(banned, MENU_JS, banned)

    def test_menu_hash_is_stripped_not_decoded(self):
        self.assertIn(
            'var hash = (location.hash || "").replace("#", "");',
            MENU_JS,
        )
        self.assertIn(
            "cats.some(function (c) { return c.id === hash; })",
            MENU_JS,
        )
        for banned in (
            "decodeURIComponent",
            "decodeURI(",
            "unescape(",
            "atob(",
            "escape(",
            "encodeURIComponent",
        ):
            self.assertNotIn(banned, MENU_JS, banned)

    def test_menu_chip_pressed_state_only_targets_data_cat(self):
        self.assertEqual(MENU_JS.count('querySelectorAll("[data-cat]")'), 2)
        self.assertIn(
            'el.setAttribute("aria-pressed", el === btn ? "true" : "false")',
            MENU_JS,
        )
        self.assertIn('el.classList.toggle("is-on", el === btn)', MENU_JS)
        self.assertIn('e.target.closest("[data-cat]")', MENU_JS)
        self.assertNotIn("chips.innerHTML", MENU_JS)
        self.assertNotIn("btn.innerHTML", MENU_JS)
        self.assertNotIn('querySelectorAll("button")', MENU_JS)
        self.assertNotIn('querySelectorAll("*")', MENU_JS)

    def test_menu_empty_categories_are_skipped_before_empty_state(self):
        self.assertIn("if (!items.length) return;", MENU_JS)
        self.assertIn("if (!shown) {", MENU_JS)
        self.assertIn(
            '<p class="menu-empty">No dishes match that search. Try another word, or call us and we will help you choose.</p>',
            MENU_JS,
        )
        blob = MENU_JS.lower()
        for banned in ("stripe", "checkout", "add to cart", "order online"):
            self.assertNotIn(banned, blob, banned)
        self.assertNotIn("if (!items.length) html +=", MENU_JS)

    def test_menu_blank_search_matches_all_items(self):
        self.assertIn("if (!state.q) return true;", MENU_JS)
        self.assertIn(
            'var hay = (item.code + " " + item.name + " " + (item.note || "")).toLowerCase();',
            MENU_JS,
        )
        self.assertIn("var items = cat.items.filter(matches);", MENU_JS)
        self.assertNotIn("if (!state.q) return false;", MENU_JS)
        self.assertNotIn("hay.indexOf(state.q) === 0", MENU_JS)
        self.assertNotIn("new RegExp(state.q)", MENU_JS)
        self.assertNotIn("item.photo", MENU_JS.split("function card", 1)[0])

    def test_menu_photo_markup_escapes_src_and_alt(self):
        self.assertIn(
            '\'<div class="dish-photo"><img src="\' + esc(item.photo) + \'" alt="\' + esc(item.name) + \'" loading="lazy" width="1200" height="900" /></div>\'',
            MENU_JS,
        )
        self.assertIn("esc(item.photo)", MENU_JS)
        self.assertIn("esc(item.name)", MENU_JS)
        self.assertNotIn("item.photo + '\"'", MENU_JS)
        self.assertNotIn("javascript:", MENU_JS)
        self.assertNotIn("srcset=", MENU_JS)
        self.assertNotIn("item.href", MENU_JS)

    def test_menu_page_states_it_does_not_take_payments(self):
        self.assertIn("This page does not take payments.", MENU)
        self.assertIn(
            "Call to order; staff confirm availability and the final total.",
            MENU,
        )
        blob = MENU.lower()
        for banned in (
            "stripe",
            "checkout",
            "add to cart",
            "pay now",
            "order online",
            "clover.com",
        ):
            self.assertNotIn(banned, blob, banned)

    def test_menu_esc_is_null_safe_and_covers_html_chars(self):
        self.assertIn(
            'return String(s || "").replace(/[&<>"\']/g, function (c) {',
            MENU_JS,
        )
        self.assertIn("function esc(s)", MENU_JS)
        self.assertNotIn("String(s).replace", MENU_JS)
        self.assertNotIn(".replace(/</g", MENU_JS)
        self.assertNotIn("innerHTML = s", MENU_JS)
        self.assertNotIn("unescape(", MENU_JS)

    def test_menu_missing_photo_is_aria_hidden_placeholder(self):
        self.assertIn(
            '\'<div class="dish-photo no-photo" aria-hidden="true"><span>\' + esc(item.code) + "</span></div>";',
            MENU_JS,
        )
        self.assertIn("item.photo", MENU_JS.split("function card", 1)[1])
        self.assertNotIn('<img src=""', MENU_JS)
        self.assertNotIn("item.photo || \"javascript:", MENU_JS)
        self.assertNotIn("backgroundImage", MENU_JS)
        self.assertNotIn("item.src", MENU_JS)

    def test_menu_dish_article_id_is_escaped_lowercase_code(self):
        self.assertIn(
            '\'<article class="dish" id="\' + esc(item.code.toLowerCase()) + \'">\'',
            MENU_JS,
        )
        self.assertIn("esc(item.code.toLowerCase())", MENU_JS)
        self.assertNotIn("id=\"' + item.code", MENU_JS)
        self.assertNotIn("id=\"' + item.name", MENU_JS)
        self.assertNotIn("id=\"' + hash", MENU_JS)
        self.assertNotIn("item.id", MENU_JS)

    def test_menu_chip_click_ignores_non_category_targets(self):
        self.assertIn('var btn = e.target.closest("[data-cat]");', MENU_JS)
        self.assertIn("if (!btn) return;", MENU_JS)
        self.assertIn('state.cat = btn.getAttribute("data-cat");', MENU_JS)
        self.assertNotIn("state.cat = e.target", MENU_JS)
        self.assertNotIn("state.cat = e.currentTarget", MENU_JS)
        self.assertNotIn("state.cat = null", MENU_JS)

    def test_menu_category_filter_skips_unselected_sections(self):
        self.assertIn(
            'if (state.cat !== "all" && state.cat !== cat.id) return;',
            MENU_JS,
        )
        self.assertIn("var items = cat.items.filter(matches);", MENU_JS)
        self.assertIn("shown += items.length;", MENU_JS)
        self.assertNotIn("state.cat !== cat.label", MENU_JS)
        self.assertNotIn("cats.filter", MENU_JS)
        self.assertNotIn("shown += cat.items.length", MENU_JS)

    def test_menu_note_is_escaped_and_omitted_when_absent(self):
        self.assertIn(
            'var note = item.note ? \'<p class="dish-note">\' + esc(item.note) + "</p>" : "";',
            MENU_JS,
        )
        self.assertIn("esc(item.note)", MENU_JS)
        self.assertNotIn("innerHTML = item.note", MENU_JS)
        self.assertNotIn("dish-note\">' + item.note", MENU_JS)
        self.assertNotIn("note || item.description", MENU_JS)
        self.assertNotIn("item.note.innerHTML", MENU_JS)

    def test_menu_section_heading_uses_escaped_label_and_filtered_count(self):
        self.assertIn(
            'html += "<h2>" + esc(cat.label) + " <span>" + items.length + "</span></h2>";',
            MENU_JS,
        )
        self.assertIn(
            'html += \'<section class="menu-section" id="\' + esc(cat.id) + \'">\';',
            MENU_JS,
        )
        self.assertNotIn("cat.items.length", MENU_JS)
        self.assertNotIn("esc(cat.items", MENU_JS)
        self.assertNotIn('cat.label + "</h2>"', MENU_JS)
        self.assertNotIn("id=\"' + cat.id", MENU_JS)

    def test_menu_control_listeners_are_null_safe(self):
        self.assertEqual(MENU_JS.count("if (chips) {"), 2)
        self.assertEqual(MENU_JS.count("if (search) {"), 1)
        self.assertEqual(MENU_JS.count("if (veg) {"), 1)
        self.assertNotIn(
            "chips.addEventListener",
            MENU_JS.split("if (chips) {", 1)[0],
        )
        self.assertNotIn(
            "search.addEventListener",
            MENU_JS.split("if (search) {", 1)[0],
        )
        self.assertNotIn(
            "veg.addEventListener",
            MENU_JS.split("if (veg) {", 1)[0],
        )

    def test_menu_hash_chip_state_uses_data_cat_equality(self):
        self.assertIn(
            'var on = el.getAttribute("data-cat") === hash;',
            MENU_JS,
        )
        self.assertIn(
            'el.setAttribute("aria-pressed", on ? "true" : "false")',
            MENU_JS,
        )
        self.assertIn('el.classList.toggle("is-on", on)', MENU_JS)
        self.assertNotIn("el.textContent === hash", MENU_JS)
        self.assertNotIn("el.innerText === hash", MENU_JS)
        self.assertNotIn("el.id === hash", MENU_JS)
        self.assertNotIn("el.innerHTML === hash", MENU_JS)

    def test_menu_empty_hash_does_not_select_a_category(self):
        self.assertIn(
            "if (hash && cats.some(function (c) { return c.id === hash; })) {",
            MENU_JS,
        )
        self.assertEqual(MENU_JS.count("state.cat = hash;"), 1)
        self.assertNotIn("if (cats.some", MENU_JS)
        self.assertNotIn('state.cat = hash || "all"', MENU_JS)
        self.assertNotIn("state.cat = hash ||", MENU_JS)
        self.assertNotIn("state.cat = location.hash", MENU_JS)

    def test_menu_dish_code_and_name_are_escaped_in_card_body(self):
        self.assertIn(
            '\'<span class="dish-code">\' + esc(item.code) + "</span>"',
            MENU_JS,
        )
        self.assertIn(
            '"<h3 class=\\"dish-name\\">" + esc(item.name) + "</h3>"',
            MENU_JS,
        )
        card = MENU_JS.split("function card", 1)[1].split("function render", 1)[0]
        self.assertIn("esc(item.code)", card)
        self.assertIn("esc(item.name)", card)
        self.assertNotIn("item.code + \"</span>\"", card)
        self.assertNotIn("item.name + \"</h3>\"", card)
        self.assertNotIn("innerHTML = item.name", MENU_JS)
        self.assertNotIn("innerHTML = item.code", MENU_JS)

    def test_menu_cards_are_mapped_from_filtered_items(self):
        self.assertIn("var items = cat.items.filter(matches);", MENU_JS)
        self.assertIn('html += items.map(card).join("");', MENU_JS)
        self.assertNotIn("cat.items.map(card)", MENU_JS)
        self.assertNotIn("cats.map(card)", MENU_JS)
        self.assertNotIn("html += card(", MENU_JS)
        self.assertNotIn("innerHTML +=", MENU_JS)

    def test_menu_render_runs_after_controls_and_once_at_boot(self):
        self.assertEqual(MENU_JS.count("render();"), 4)
        self.assertIn(
            'chips.addEventListener("click", function (e) {',
            MENU_JS,
        )
        chip = MENU_JS.split('chips.addEventListener("click"', 1)[1].split(
            "var search", 1
        )[0]
        self.assertIn("render();", chip)
        search = MENU_JS.split('search.addEventListener("input"', 1)[1].split(
            "var veg", 1
        )[0]
        self.assertIn("render();", search)
        veg = MENU_JS.split('veg.addEventListener("click"', 1)[1].split(
            "var hash", 1
        )[0]
        self.assertIn("render();", veg)
        after_hash = MENU_JS.split("var hash =", 1)[1]
        self.assertIn("state.cat = hash;", after_hash)
        self.assertLess(after_hash.index("state.cat = hash;"), after_hash.index("render();"))
        self.assertEqual(after_hash.count("render();"), 1)
        self.assertTrue(after_hash.strip().endswith("render();\n})();"))

    def test_menu_empty_state_replaces_markup_not_appends(self):
        self.assertIn("if (!shown) {", MENU_JS)
        self.assertIn(
            'html = \'<p class="menu-empty">No dishes match that search. Try another word, or call us and we will help you choose.</p>\';',
            MENU_JS,
        )
        empty = MENU_JS.split("if (!shown) {", 1)[1].split("root.innerHTML", 1)[0]
        self.assertIn("html =", empty)
        self.assertNotIn("html +=", empty)
        self.assertNotIn("root.innerHTML +=", MENU_JS)
        self.assertNotIn("insertAdjacentHTML", MENU_JS)

    def test_menu_search_match_is_case_insensitive_substring(self):
        self.assertIn(
            'var hay = (item.code + " " + item.name + " " + (item.note || "")).toLowerCase();',
            MENU_JS,
        )
        self.assertIn("return hay.indexOf(state.q) !== -1;", MENU_JS)
        self.assertIn("state.q = search.value.trim().toLowerCase();", MENU_JS)
        self.assertNotIn("hay.indexOf(state.q) === 0", MENU_JS)
        self.assertNotIn("new RegExp(state.q)", MENU_JS)
        self.assertNotIn("hay === state.q", MENU_JS)
        self.assertNotIn("hay.startsWith(state.q)", MENU_JS)
        self.assertNotIn("decodeURIComponent(state.q)", MENU_JS)

    def test_menu_matches_applies_veg_before_search(self):
        matches = MENU_JS.split("function matches", 1)[1].split("function card", 1)[0]
        veg = matches.index(
            'if (state.veg && item.tags.indexOf("veg") === -1) return false;'
        )
        blank = matches.index("if (!state.q) return true;")
        hay = matches.index("var hay =")
        self.assertLess(veg, blank)
        self.assertLess(blank, hay)
        self.assertNotIn("if (!state.q) return false;", matches)
        self.assertNotIn("item.photo", matches)
        self.assertNotIn("item.href", matches)
        self.assertNotIn("item.price", matches)

    def test_menu_search_hay_omits_photo_and_undefined_notes(self):
        hay = (
            'var hay = (item.code + " " + item.name + " " + (item.note || "")).toLowerCase();'
        )
        self.assertIn(hay, MENU_JS)
        hay_line = [
            line.strip() for line in MENU_JS.splitlines() if "var hay =" in line
        ]
        self.assertEqual(hay_line, [hay])
        self.assertNotIn("item.photo", hay_line[0])
        self.assertNotIn("item.tags", hay_line[0])
        self.assertNotIn("String(item.note)", MENU_JS)
        self.assertNotIn("item.note.toLowerCase()", MENU_JS)
        self.assertNotIn("JSON.stringify(item)", MENU_JS)

    def test_menu_esc_entity_map_covers_quote_and_amp(self):
        self.assertIn(
            'return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", \'"\': "&quot;", "\'": "&#39;" })[c];',
            MENU_JS,
        )
        esc = MENU_JS.split("function esc(s)", 1)[1].split("function matches", 1)[0]
        self.assertIn('"&amp;"', esc)
        self.assertIn('"&lt;"', esc)
        self.assertIn('"&gt;"', esc)
        self.assertIn('"&quot;"', esc)
        self.assertIn('"&#39;"', esc)
        self.assertNotIn("&apos;", MENU_JS)
        self.assertNotIn("encodeURIComponent(s)", MENU_JS)
        self.assertNotIn("he.encode", MENU_JS)

    def test_menu_boot_returns_before_listeners(self):
        prologue, rest = MENU_JS.split(
            "if (!root || !window.DEAR_SAIGON_MENU) return;", 1
        )
        self.assertNotIn("addEventListener", prologue)
        self.assertNotIn("innerHTML", prologue)
        self.assertNotIn("render();", prologue)
        self.assertIn("addEventListener", rest)
        self.assertIn("root.innerHTML = html;", rest)
        self.assertIn("render();", rest)
        self.assertNotIn("window.DEAR_SAIGON_MENU =", MENU_JS)

    def test_menu_runtime_is_a_single_iife_without_hours_or_network(self):
        self.assertTrue(MENU_JS.lstrip().startswith("(function () {"))
        self.assertTrue(MENU_JS.rstrip().endswith("})();"))
        self.assertEqual(MENU_JS.count("(function () {"), 1)
        self.assertNotIn("var HOURS", MENU_JS)
        self.assertNotIn("IntersectionObserver", MENU_JS)
        self.assertNotIn("fetch(", MENU_JS)
        self.assertNotIn("XMLHttpRequest", MENU_JS)
        self.assertNotIn("WebSocket", MENU_JS)
        self.assertNotIn("importScripts", MENU_JS)

    def test_watchdog_dns_python_has_no_process_or_file_io(self):
        watchdog = (ROOT / ".github" / "workflows" / "watchdog.yml").read_text(
            encoding="utf-8"
        )
        dns_block = watchdog.split("# 2) Observe custom-domain DNS", 1)[1].split(
            "# 3)", 1
        )[0]
        self.assertIn("socket.gethostbyname('$DOMAIN')", dns_block)
        for banned in (
            "subprocess",
            "os.system",
            "os.popen",
            "eval(",
            "exec(",
            "pathlib",
            "open(",
            "urllib",
            "http.client",
            "requests",
            "shutil",
            "socket.create_connection",
            "socket.socket",
        ):
            self.assertNotIn(banned, dns_block, banned)
        self.assertNotIn("curl", dns_block)
        self.assertNotIn("alerts=", dns_block)

    def test_menu_shown_count_starts_at_zero(self):
        render = MENU_JS.split("function render()", 1)[1].split("var chips", 1)[0]
        self.assertIn('var html = "";', render)
        self.assertIn("var shown = 0;", render)
        self.assertIn("shown += items.length;", render)
        self.assertIn("if (!shown) {", render)
        self.assertLess(render.index("var shown = 0;"), render.index("shown += items.length;"))
        self.assertLess(render.index("shown += items.length;"), render.index("if (!shown) {"))
        self.assertNotIn("shown += cat.items.length", MENU_JS)
        self.assertNotIn("var shown = cat.items.length", MENU_JS)
        self.assertNotIn("var shown = cats.length", MENU_JS)

    def test_menu_cats_is_a_boot_time_snapshot(self):
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)
        self.assertIn("var cats = window.DEAR_SAIGON_MENU;", MENU_JS)
        self.assertEqual(MENU_JS.count("window.DEAR_SAIGON_MENU"), 2)
        self.assertNotIn("window.DEAR_SAIGON_MENU =", MENU_JS)
        self.assertNotIn("window.DEAR_SAIGON_MENU.forEach", MENU_JS)
        render = MENU_JS.split("function render()", 1)[1]
        self.assertNotIn("window.DEAR_SAIGON_MENU", render)
        self.assertIn("cats.forEach", render)

    def test_menu_search_trims_before_lowercase(self):
        self.assertIn("state.q = search.value.trim().toLowerCase();", MENU_JS)
        self.assertNotIn("search.value.toLowerCase().trim()", MENU_JS)
        self.assertNotIn("search.value.toLowerCase()", MENU_JS)
        self.assertIn("if (!state.q) return true;", MENU_JS)
        self.assertNotIn("encodeURIComponent(search.value)", MENU_JS)
        self.assertNotIn("decodeURIComponent(search.value)", MENU_JS)
        self.assertNotIn("search.innerHTML", MENU_JS)

    def test_menu_innerhtml_runs_after_section_loop(self):
        render = MENU_JS.split("function render()", 1)[1].split("var chips", 1)[0]
        self.assertIn("cats.forEach", render)
        self.assertIn("if (!shown) {", render)
        self.assertIn("root.innerHTML = html;", render)
        self.assertLess(render.index("cats.forEach"), render.index("if (!shown) {"))
        self.assertLess(render.index("if (!shown) {"), render.index("root.innerHTML = html;"))
        self.assertNotIn("root.innerHTML =", render.split("cats.forEach", 1)[0])
        self.assertEqual(render.count("root.innerHTML"), 1)
        self.assertNotIn("innerHTML +=", render)

    def test_menu_photo_markup_is_exclusive(self):
        card = MENU_JS.split("function card(item)", 1)[1].split("function render", 1)[0]
        self.assertIn("var photo = item.photo", card)
        photo_assign = card.split("var photo =", 1)[1].split("var tags", 1)[0]
        self.assertIn("?", photo_assign)
        self.assertIn(":", photo_assign)
        self.assertLess(photo_assign.index("?"), photo_assign.index(":"))
        img_branch, placeholder = photo_assign.split(":", 1)
        self.assertIn("<img", img_branch)
        self.assertIn("esc(item.photo)", img_branch)
        self.assertNotIn("no-photo", img_branch)
        self.assertIn("no-photo", placeholder)
        self.assertIn("esc(item.code)", placeholder)
        self.assertNotIn("<img", placeholder)
        self.assertNotIn("esc(item.photo)", placeholder)
        self.assertNotIn("photo +=", card)
        self.assertNotIn("innerHTML +=", card)

    def test_menu_filter_does_not_mutate_category_items(self):
        render = MENU_JS.split("function render()", 1)[1].split("var chips", 1)[0]
        self.assertIn("var items = cat.items.filter(matches);", render)
        self.assertIn("items.map(card)", render)
        self.assertNotIn("cat.items =", MENU_JS)
        self.assertNotIn("cat.items.splice", MENU_JS)
        self.assertNotIn("cat.items.pop", MENU_JS)
        self.assertNotIn("cat.items.push", MENU_JS)
        self.assertNotIn("cat.items.length =", MENU_JS)
        self.assertNotIn(".splice(", MENU_JS)
        self.assertNotIn("cats.pop", MENU_JS)
        self.assertNotIn("cats.push", MENU_JS)
        self.assertNotIn("cats.length =", MENU_JS)

    def test_menu_tag_checks_are_independent(self):
        card = MENU_JS.split("function card(item)", 1)[1].split("function render", 1)[0]
        self.assertIn(
            'if (item.tags.indexOf("veg") !== -1) tags += \'<span class="tag tag-veg">Vegetarian</span>\';',
            card,
        )
        self.assertIn(
            'if (item.tags.indexOf("spicy") !== -1) tags += \'<span class="tag tag-spicy">Spicy</span>\';',
            card,
        )
        veg = card.index('if (item.tags.indexOf("veg") !== -1)')
        spicy = card.index('if (item.tags.indexOf("spicy") !== -1)')
        self.assertLess(veg, spicy)
        self.assertNotIn("else if (item.tags.indexOf", MENU_JS)
        self.assertNotIn('indexOf("veg") === 0', MENU_JS)
        self.assertNotIn('indexOf("spicy") === 0', MENU_JS)
        self.assertNotIn("tags = item.tags", MENU_JS)

    def test_menu_dom_lookups_are_the_four_control_ids(self):
        ids = re.findall(r'getElementById\("([^"]+)"\)', MENU_JS)
        self.assertEqual(ids, ["menuApp", "menuChips", "menuSearch", "vegFilter"])
        self.assertNotIn("getElementById(hash)", MENU_JS)
        self.assertNotIn("getElementById(state", MENU_JS)
        self.assertNotIn('querySelector("#"', MENU_JS)
        self.assertNotIn("querySelector(hash)", MENU_JS)
        self.assertNotIn("querySelector(state", MENU_JS)
        self.assertNotIn("dataset", MENU_JS)

    def test_menu_dish_foot_only_interpolates_tags(self):
        card = MENU_JS.split("function card(item)", 1)[1].split("function render", 1)[0]
        self.assertIn('\'<div class="dish-foot">\' + tags + "</div>"', card)
        self.assertIn('var tags = "";', card)
        self.assertNotIn("item.tags.join", MENU_JS)
        self.assertNotIn("JSON.stringify(item.tags)", MENU_JS)
        self.assertNotIn("esc(item.tags)", MENU_JS)
        self.assertNotIn("item.tags.map", MENU_JS)
        self.assertNotIn("innerHTML = tags", MENU_JS)
        self.assertNotIn("dish-foot\">' + item.", card)

    def test_menu_set_attribute_is_aria_pressed_only(self):
        attrs = re.findall(r'setAttribute\("([^"]+)"', MENU_JS)
        self.assertEqual(set(attrs), {"aria-pressed"})
        self.assertGreaterEqual(len(attrs), 2)
        for banned in (
            "onclick",
            "onerror",
            "href",
            "src",
            "srcdoc",
            "action",
            "style",
        ):
            self.assertNotIn(f'setAttribute("{banned}"', MENU_JS, banned)
        self.assertNotIn("setAttribute(hash", MENU_JS)
        self.assertNotIn("setAttribute(state", MENU_JS)

    def test_menu_section_html_appends_after_empty_skip(self):
        render = MENU_JS.split("function render()", 1)[1].split("var chips", 1)[0]
        loop = render.split("cats.forEach", 1)[1]
        self.assertLess(
            loop.index('if (state.cat !== "all" && state.cat !== cat.id) return;'),
            loop.index("var items = cat.items.filter(matches);"),
        )
        self.assertLess(
            loop.index("var items = cat.items.filter(matches);"),
            loop.index("if (!items.length) return;"),
        )
        self.assertLess(
            loop.index("if (!items.length) return;"),
            loop.index("shown += items.length;"),
        )
        self.assertLess(
            loop.index("shown += items.length;"),
            loop.index("html += '<section"),
        )
        skipped = loop.split("if (!items.length) return;", 1)[0]
        self.assertNotIn("html +=", skipped)
        self.assertNotIn("root.innerHTML", skipped)

    def test_menu_does_not_write_hours_or_poll(self):
        self.assertNotIn("data-hours-pill", MENU_JS)
        self.assertNotIn("status-text", MENU_JS)
        self.assertNotIn("computeStatus", MENU_JS)
        self.assertNotIn("torontoNow", MENU_JS)
        self.assertNotIn("setInterval", MENU_JS)
        self.assertNotIn("setTimeout", MENU_JS)
        self.assertNotIn("requestAnimationFrame", MENU_JS)
        self.assertNotIn("IntersectionObserver", MENU_JS)

    def test_menu_photo_dimensions_are_literals(self):
        card = MENU_JS.split("function card(item)", 1)[1].split("function render", 1)[0]
        self.assertIn('loading="lazy" width="1200" height="900"', card)
        self.assertNotIn("item.width", MENU_JS)
        self.assertNotIn("item.height", MENU_JS)
        self.assertNotIn("item.loading", MENU_JS)
        self.assertNotIn("width=\"' +", MENU_JS)
        self.assertNotIn("height=\"' +", MENU_JS)
        self.assertNotIn("esc(item.width)", MENU_JS)
        self.assertNotIn("esc(item.height)", MENU_JS)

    def test_menu_empty_state_does_not_interpolate_query(self):
        empty = MENU_JS.split("if (!shown) {", 1)[1].split("root.innerHTML", 1)[0]
        self.assertIn(
            'html = \'<p class="menu-empty">No dishes match that search. Try another word, or call us and we will help you choose.</p>\';',
            empty,
        )
        self.assertNotIn("state.q", empty)
        self.assertNotIn("state.cat", empty)
        self.assertNotIn("hash", empty)
        self.assertNotIn("esc(state", empty)
        self.assertNotIn("search.value", empty)
        self.assertNotIn("html +=", empty)

    def test_menu_get_attribute_is_data_cat_only(self):
        attrs = re.findall(r'getAttribute\("([^"]+)"', MENU_JS)
        self.assertEqual(set(attrs), {"data-cat"})
        self.assertGreaterEqual(len(attrs), 2)
        for banned in (
            "onclick",
            "href",
            "src",
            "id",
            "name",
            "value",
            "aria-pressed",
        ):
            self.assertNotIn(f'getAttribute("{banned}"', MENU_JS, banned)
        self.assertNotIn("getAttribute(hash", MENU_JS)
        self.assertNotIn("getAttribute(state", MENU_JS)

    def test_menu_closest_is_data_cat_only(self):
        selectors = re.findall(r'\.closest\("([^"]+)"\)', MENU_JS)
        self.assertEqual(selectors, ["[data-cat]"])
        self.assertIn('var btn = e.target.closest("[data-cat]");', MENU_JS)
        self.assertIn("if (!btn) return;", MENU_JS)
        for banned in (
            "closest(\"button\")",
            "closest(\"a\")",
            "closest(\"*\")",
            "closest(\".chip\")",
            "closest(hash",
            "closest(state",
            "closest(e.target",
        ):
            self.assertNotIn(banned, MENU_JS, banned)
        self.assertNotIn("parentElement.closest", MENU_JS)

    def test_menu_classlist_toggle_is_is_on_only(self):
        tokens = re.findall(r'classList\.toggle\("([^"]+)"', MENU_JS)
        self.assertEqual(tokens, ["is-on", "is-on", "is-on"])
        self.assertNotIn("classList.add", MENU_JS)
        self.assertNotIn("classList.remove", MENU_JS)
        self.assertNotIn('classList.toggle("is-open"', MENU_JS)
        self.assertNotIn('classList.toggle("is-closed"', MENU_JS)
        self.assertNotIn("className =", MENU_JS)
        self.assertNotIn("classList.toggle(hash", MENU_JS)
        self.assertNotIn("classList.toggle(state", MENU_JS)

    def test_menu_query_selector_all_is_data_cat_only(self):
        selectors = re.findall(r'querySelectorAll\("([^"]+)"\)', MENU_JS)
        self.assertEqual(selectors, ["[data-cat]", "[data-cat]"])
        self.assertNotIn("querySelectorAll('*')", MENU_JS)
        self.assertNotIn('querySelectorAll("button")', MENU_JS)
        self.assertNotIn('querySelectorAll(".chip")', MENU_JS)
        self.assertNotIn("querySelectorAll(hash", MENU_JS)
        self.assertNotIn("querySelectorAll(state", MENU_JS)
        self.assertNotIn("data-hours-pill", MENU_JS)
        self.assertNotIn("getElementsByClassName", MENU_JS)
        self.assertNotIn("getElementsByTagName", MENU_JS)

    def test_menu_document_api_is_get_element_by_id_only(self):
        apis = re.findall(r"\bdocument\.(\w+)", MENU_JS)
        self.assertEqual(apis, ["getElementById"] * 4)
        self.assertEqual(
            re.findall(r'getElementById\("([^"]+)"\)', MENU_JS),
            ["menuApp", "menuChips", "menuSearch", "vegFilter"],
        )
        self.assertNotIn("document.body", MENU_JS)
        self.assertNotIn("document.documentElement", MENU_JS)
        self.assertNotIn("document.cookie", MENU_JS)
        self.assertNotIn("document.write", MENU_JS)

    def test_menu_has_no_query_selector_single(self):
        self.assertEqual(re.findall(r"(?<!All)querySelector\(", MENU_JS), [])
        self.assertEqual(
            re.findall(r'querySelectorAll\("([^"]+)"\)', MENU_JS),
            ["[data-cat]", "[data-cat]"],
        )
        self.assertNotIn("querySelector(hash", MENU_JS)
        self.assertNotIn("querySelector(state", MENU_JS)
        self.assertNotIn("querySelector(btn", MENU_JS)
        self.assertNotIn("querySelectorAll('*')", MENU_JS)

    def test_menu_chip_and_veg_mutations_run_before_render(self):
        chip = MENU_JS.split('chips.addEventListener("click"', 1)[1].split(
            "var search", 1
        )[0]
        self.assertLess(
            chip.index('state.cat = btn.getAttribute("data-cat");'),
            chip.index("render();"),
        )
        self.assertLess(
            chip.index('el.setAttribute("aria-pressed"'),
            chip.index("render();"),
        )
        self.assertLess(
            chip.index('el.classList.toggle("is-on"'),
            chip.index("render();"),
        )
        self.assertEqual(chip.count("render();"), 1)
        veg = MENU_JS.split('veg.addEventListener("click"', 1)[1].split(
            "var hash", 1
        )[0]
        self.assertLess(veg.index("state.veg = !state.veg;"), veg.index("render();"))
        self.assertLess(veg.index("setAttribute"), veg.index("render();"))
        self.assertEqual(veg.count("render();"), 1)

    def test_menu_search_listener_only_assigns_query(self):
        search = MENU_JS.split('search.addEventListener("input"', 1)[1].split(
            "var veg", 1
        )[0]
        self.assertIn("state.q = search.value.trim().toLowerCase();", search)
        self.assertEqual(search.count("render();"), 1)
        self.assertLess(
            search.index("state.q = search.value.trim().toLowerCase();"),
            search.index("render();"),
        )
        self.assertNotIn("state.cat", search)
        self.assertNotIn("state.veg", search)
        self.assertNotIn("setAttribute", search)
        self.assertNotIn("classList", search)
        self.assertNotIn("innerHTML", search)
        self.assertNotIn("location.hash", search)

    def test_menu_hash_block_is_boot_time_only(self):
        hash_block = MENU_JS.split("var hash =", 1)[1].rsplit("render();", 1)[0]
        self.assertIn(
            '(location.hash || "").replace("#", "")',
            hash_block,
        )
        self.assertIn(
            "cats.some(function (c) { return c.id === hash; })",
            hash_block,
        )
        self.assertIn("state.cat = hash;", hash_block)
        self.assertNotIn("addEventListener", hash_block)
        self.assertNotIn("innerHTML", hash_block)
        self.assertNotIn("search.value", hash_block)
        self.assertNotIn("state.q", hash_block)
        self.assertNotIn("state.veg", hash_block)
        self.assertNotIn("hashchange", hash_block)

    def test_menu_innerhtml_assignment_is_exactly_once_on_root(self):
        self.assertEqual(MENU_JS.count("innerHTML"), 1)
        self.assertEqual(re.findall(r"(\w+)\.innerHTML\s*=", MENU_JS), ["root"])
        self.assertEqual(MENU_JS.count("root.innerHTML = html;"), 1)
        self.assertNotIn("chips.innerHTML", MENU_JS)
        self.assertNotIn("document.body.innerHTML", MENU_JS)
        self.assertNotIn("innerHTML +=", MENU_JS)
        self.assertNotIn("insertAdjacentHTML", MENU_JS)

    def test_menu_veg_listener_only_toggles_veg(self):
        veg = MENU_JS.split('veg.addEventListener("click"', 1)[1].split(
            "var hash", 1
        )[0]
        self.assertIn("state.veg = !state.veg;", veg)
        self.assertEqual(veg.count("render();"), 1)
        self.assertLess(veg.index("state.veg = !state.veg;"), veg.index("render();"))
        self.assertNotIn("state.cat", veg)
        self.assertNotIn("state.q", veg)
        self.assertNotIn("innerHTML", veg)
        self.assertNotIn("location.hash", veg)
        self.assertNotIn("search.value", veg)
        self.assertNotIn("data-cat", veg)

    def test_menu_chip_listener_does_not_assign_query_or_veg(self):
        chip = MENU_JS.split('chips.addEventListener("click"', 1)[1].split(
            "var search", 1
        )[0]
        self.assertIn('state.cat = btn.getAttribute("data-cat");', chip)
        self.assertEqual(chip.count("render();"), 1)
        self.assertNotIn("state.q", chip)
        self.assertNotIn("state.veg", chip)
        self.assertNotIn("innerHTML", chip)
        self.assertNotIn("location.hash", chip)
        self.assertNotIn("search.value", chip)
        self.assertNotIn("DEAR_SAIGON_MENU", chip)

    def test_menu_location_api_is_hash_read_only(self):
        self.assertEqual(re.findall(r"\blocation\.(\w+)", MENU_JS), ["hash"])
        self.assertEqual(MENU_JS.count("location.hash"), 1)
        self.assertIn(
            'var hash = (location.hash || "").replace("#", "");',
            MENU_JS,
        )
        self.assertNotIn("location.hash =", MENU_JS)
        self.assertNotIn("window.location", MENU_JS)
        self.assertNotIn("location.assign", MENU_JS)
        self.assertNotIn("location.replace", MENU_JS)
        self.assertNotIn("location.search", MENU_JS)
        self.assertNotIn("location.href", MENU_JS)

    def test_menu_window_api_is_menu_data_read_only(self):
        self.assertEqual(
            re.findall(r"\bwindow\.(\w+)", MENU_JS),
            ["DEAR_SAIGON_MENU", "DEAR_SAIGON_MENU"],
        )
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)
        self.assertIn("var cats = window.DEAR_SAIGON_MENU;", MENU_JS)
        self.assertNotIn("window.DEAR_SAIGON_MENU =", MENU_JS)
        self.assertNotIn("window.location", MENU_JS)
        self.assertNotIn("window.open", MENU_JS)
        self.assertNotIn("window.HOURS", MENU_JS)
        self.assertNotIn("window.render", MENU_JS)
        self.assertNotIn("window.state", MENU_JS)
        self.assertNotIn("window.esc", MENU_JS)

    def test_menu_hash_block_does_not_call_render(self):
        hash_block = MENU_JS.split("var hash =", 1)[1].rsplit("render();", 1)[0]
        self.assertIn("state.cat = hash;", hash_block)
        self.assertIn(
            "cats.some(function (c) { return c.id === hash; })",
            hash_block,
        )
        self.assertNotIn("render();", hash_block)
        self.assertNotIn("innerHTML", hash_block)
        self.assertNotIn("state.q", hash_block)
        self.assertNotIn("state.veg", hash_block)
        self.assertTrue(MENU_JS.rstrip().endswith("render();\n})();"))

    def test_menu_iteration_is_cats_matches_and_card_only(self):
        self.assertEqual(MENU_JS.count(".forEach("), 3)
        self.assertIn("cats.forEach(function (cat) {", MENU_JS)
        self.assertEqual(
            MENU_JS.count('chips.querySelectorAll("[data-cat]").forEach'),
            2,
        )
        self.assertEqual(re.findall(r"\.filter\((\w+)\)", MENU_JS), ["matches"])
        self.assertEqual(re.findall(r"\.map\((\w+)\)", MENU_JS), ["card"])
        self.assertIn("var items = cat.items.filter(matches);", MENU_JS)
        self.assertIn('html += items.map(card).join("");', MENU_JS)
        self.assertNotIn("items.forEach", MENU_JS)
        self.assertNotIn("tags.forEach", MENU_JS)
        self.assertNotIn(".map(esc)", MENU_JS)
        self.assertNotIn("JSON.parse", MENU_JS)
        self.assertNotIn("cat.items.forEach", MENU_JS)

    def test_menu_esc_call_sites_are_item_and_cat_fields_only(self):
        self.assertEqual(
            re.findall(
                r"esc\(((?:item|cat)\.[A-Za-z]+(?:\.[A-Za-z]+\(\))?)\)",
                MENU_JS,
            ),
            [
                "item.photo",
                "item.name",
                "item.code",
                "item.note",
                "item.code.toLowerCase()",
                "item.code",
                "item.name",
                "cat.id",
                "cat.label",
            ],
        )
        self.assertNotIn("esc(hash)", MENU_JS)
        self.assertNotIn("esc(state", MENU_JS)
        self.assertNotIn("esc(item.tags", MENU_JS)
        self.assertNotIn("esc(item.href", MENU_JS)
        self.assertNotIn("esc(location", MENU_JS)
        self.assertNotIn("esc(window", MENU_JS)

    def test_menu_html_concat_is_section_heading_grid_and_cards_only(self):
        self.assertEqual(
            re.findall(r"html \+= (.+);", MENU_JS),
            [
                '\'<section class="menu-section" id="\' + esc(cat.id) + \'">\'',
                '"<h2>" + esc(cat.label) + " <span>" + items.length + "</span></h2>"',
                '\'<div class="menu-grid">\'',
                'items.map(card).join("")',
                '"</div></section>"',
            ],
        )
        render = MENU_JS.split("function render()", 1)[1].split("var chips", 1)[0]
        self.assertIn('var html = "";', render)
        self.assertIn(
            'html = \'<p class="menu-empty">No dishes match that search. Try another word, or call us and we will help you choose.</p>\';',
            render,
        )
        self.assertNotIn("html += state", MENU_JS)
        self.assertNotIn("html += hash", MENU_JS)
        self.assertNotIn("html += item.", MENU_JS)
        self.assertNotIn("innerHTML +=", MENU_JS)

    def test_menu_indexof_is_tags_and_search_hay_only(self):
        self.assertEqual(
            re.findall(r"(\w+)\.indexOf\(([^)]+)\)", MENU_JS),
            [
                ("tags", '"veg"'),
                ("hay", "state.q"),
                ("tags", '"veg"'),
                ("tags", '"spicy"'),
            ],
        )
        self.assertNotIn("indexOf(hash)", MENU_JS)
        self.assertNotIn("indexOf(location", MENU_JS)
        self.assertNotIn("indexOf(item.href", MENU_JS)
        self.assertNotIn("indexOf(\"http", MENU_JS)
        self.assertNotIn(".includes(", MENU_JS)
        self.assertNotIn("indexOf(item.photo", MENU_JS)

    def test_menu_some_and_join_are_known_id_and_cards_only(self):
        self.assertEqual(MENU_JS.count(".some("), 1)
        self.assertIn(
            "cats.some(function (c) { return c.id === hash; })",
            MENU_JS,
        )
        self.assertEqual(re.findall(r"\.join\(([^)]*)\)", MENU_JS), ['""'])
        self.assertIn('items.map(card).join("")', MENU_JS)
        self.assertNotIn("c.label === hash", MENU_JS)
        self.assertNotIn("c.items.some", MENU_JS)
        self.assertNotIn("tags.join", MENU_JS)
        self.assertNotIn("item.tags.join", MENU_JS)
        self.assertNotIn("hash.split", MENU_JS)
        self.assertNotIn(".includes(hash)", MENU_JS)

    def test_menu_replace_is_esc_and_hash_strip_only(self):
        self.assertEqual(MENU_JS.count(".replace("), 2)
        self.assertIn(
            'return String(s || "").replace(/[&<>"\']/g, function (c) {',
            MENU_JS,
        )
        self.assertIn(
            'var hash = (location.hash || "").replace("#", "");',
            MENU_JS,
        )
        self.assertNotIn("decodeURIComponent", MENU_JS)
        self.assertNotIn("decodeURI(", MENU_JS)
        self.assertNotIn("unescape(", MENU_JS)
        self.assertNotIn(".replace(state", MENU_JS)
        self.assertNotIn("replace(/#/g", MENU_JS)

    def test_menu_functions_are_exactly_the_render_set(self):
        self.assertEqual(
            re.findall(r"function (\w+)\(", MENU_JS),
            ["esc", "matches", "card", "render"],
        )
        self.assertIn("function esc(s)", MENU_JS)
        self.assertIn("function matches(item)", MENU_JS)
        self.assertIn("function card(item)", MENU_JS)
        self.assertIn("function render()", MENU_JS)
        self.assertNotIn("function fetch", MENU_JS)
        self.assertNotIn("function order", MENU_JS)
        self.assertNotIn("function pay", MENU_JS)
        self.assertNotIn("function checkout", MENU_JS)
        self.assertNotIn("export ", MENU_JS)
        self.assertNotIn("module.exports", MENU_JS)

    def test_menu_has_no_constructors_or_numeric_parsers(self):
        self.assertEqual(re.findall(r"\bnew ([A-Za-z.]+)", MENU_JS), [])
        self.assertNotIn("parseInt", MENU_JS)
        self.assertNotIn("parseFloat", MENU_JS)
        self.assertNotIn("Number.parseInt", MENU_JS)
        self.assertNotIn("Number(", MENU_JS)
        for banned in (
            "XMLHttpRequest",
            "Worker",
            "Blob",
            "WebSocket",
            "Image",
            "Function",
            "Promise",
            "Date",
            "Intl",
        ):
            self.assertNotIn(f"new {banned}", MENU_JS, banned)
            self.assertNotIn(banned, MENU_JS, banned)

    def test_menu_tolowercase_is_search_hay_and_code_id_only(self):
        self.assertEqual(MENU_JS.count(".toLowerCase()"), 3)
        self.assertIn(
            'var hay = (item.code + " " + item.name + " " + (item.note || "")).toLowerCase();',
            MENU_JS,
        )
        self.assertIn("search.value.trim().toLowerCase()", MENU_JS)
        self.assertIn("esc(item.code.toLowerCase())", MENU_JS)
        self.assertNotIn("hash.toLowerCase", MENU_JS)
        self.assertNotIn("item.name.toLowerCase", MENU_JS)
        self.assertNotIn("location.hash.toLowerCase", MENU_JS)
        self.assertNotIn("item.photo.toLowerCase", MENU_JS)
        self.assertNotIn("cat.id.toLowerCase", MENU_JS)

    def test_menu_trim_is_search_input_only(self):
        self.assertEqual(MENU_JS.count(".trim("), 1)
        self.assertIn("state.q = search.value.trim().toLowerCase();", MENU_JS)
        self.assertNotIn("hash.trim", MENU_JS)
        self.assertNotIn("item.name.trim", MENU_JS)
        self.assertNotIn("item.note.trim", MENU_JS)
        self.assertNotIn("cat.id.trim", MENU_JS)
        self.assertNotIn("search.value.toLowerCase().trim()", MENU_JS)
        self.assertNotIn(".trimStart(", MENU_JS)
        self.assertNotIn(".trimEnd(", MENU_JS)

    def test_menu_string_coercion_is_esc_only(self):
        self.assertEqual(MENU_JS.count("String("), 1)
        self.assertIn('return String(s || "").replace(/[&<>"\']/g, function (c) {', MENU_JS)
        self.assertNotIn("String(hash)", MENU_JS)
        self.assertNotIn("String(item", MENU_JS)
        self.assertNotIn("String(state", MENU_JS)
        self.assertNotIn("new String", MENU_JS)
        self.assertNotIn("toString(", MENU_JS)
        self.assertNotIn("JSON.stringify", MENU_JS)

    def test_menu_regex_is_esc_charset_only(self):
        self.assertEqual(MENU_JS.count(".replace(/"), 1)
        self.assertIn(
            'return String(s || "").replace(/[&<>"\']/g, function (c) {',
            MENU_JS,
        )
        self.assertEqual(
            re.findall(r"replace\(/([^/]+)/(\w*)", MENU_JS),
            [('[&<>"\']', "g")],
        )
        self.assertNotIn("new RegExp", MENU_JS)
        self.assertNotIn("RegExp(", MENU_JS)
        self.assertNotIn(".match(", MENU_JS)
        self.assertNotIn(".search(", MENU_JS)
        self.assertNotIn(".split(/", MENU_JS)
        self.assertNotIn("replace(/#/", MENU_JS)
        self.assertNotIn("replace(/</g", MENU_JS)

    def test_menu_or_fallbacks_are_empty_string_only(self):
        self.assertEqual(MENU_JS.count("||"), 4)
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)
        self.assertIn('return String(s || "").replace(/[&<>"\']/g, function (c) {', MENU_JS)
        self.assertIn(
            'var hay = (item.code + " " + item.name + " " + (item.note || "")).toLowerCase();',
            MENU_JS,
        )
        self.assertIn(
            'var hash = (location.hash || "").replace("#", "");',
            MENU_JS,
        )
        self.assertNotIn("|| item.name", MENU_JS)
        self.assertNotIn("|| item.href", MENU_JS)
        self.assertNotIn("|| item.photo", MENU_JS)
        self.assertNotIn("|| []", MENU_JS)
        self.assertNotIn("|| true", MENU_JS)
        self.assertNotIn("s || s", MENU_JS)

    def test_menu_has_no_template_literals_arrows_or_modules(self):
        self.assertNotIn("`", MENU_JS)
        self.assertNotIn("=>", MENU_JS)
        self.assertNotIn("${", MENU_JS)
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
            self.assertNotIn(banned, MENU_JS, banned)
        self.assertNotIn("while (", MENU_JS)
        self.assertNotIn("for (", MENU_JS)
        self.assertIn("(function () {", MENU_JS)

    def test_menu_comparisons_are_category_tag_and_hash_only(self):
        self.assertEqual(MENU_JS.count("==="), 5)
        self.assertEqual(MENU_JS.count("!=="), 5)
        loose = MENU_JS.replace("===", "").replace("!==", "")
        self.assertNotIn("==", loose)
        self.assertNotIn("!=", loose)
        self.assertIn(
            'if (state.veg && item.tags.indexOf("veg") === -1) return false;',
            MENU_JS,
        )
        self.assertIn("return hay.indexOf(state.q) !== -1;", MENU_JS)
        self.assertIn(
            'if (item.tags.indexOf("veg") !== -1) tags += \'<span class="tag tag-veg">Vegetarian</span>\';',
            MENU_JS,
        )
        self.assertIn(
            'if (item.tags.indexOf("spicy") !== -1) tags += \'<span class="tag tag-spicy">Spicy</span>\';',
            MENU_JS,
        )
        self.assertIn(
            'if (state.cat !== "all" && state.cat !== cat.id) return;',
            MENU_JS,
        )
        self.assertIn('el.setAttribute("aria-pressed", el === btn ? "true" : "false");', MENU_JS)
        self.assertIn('el.classList.toggle("is-on", el === btn);', MENU_JS)
        self.assertIn(
            "if (hash && cats.some(function (c) { return c.id === hash; })) {",
            MENU_JS,
        )
        self.assertIn('var on = el.getAttribute("data-cat") === hash;', MENU_JS)
        self.assertNotIn("== hash", loose)
        self.assertNotIn("c.label === hash", MENU_JS)
        self.assertNotIn("item.photo ===", MENU_JS)
        self.assertNotIn("item.price", MENU_JS)

    def test_menu_ternaries_are_photo_note_and_aria_only(self):
        self.assertEqual(MENU_JS.count(" ? "), 5)
        self.assertIn(
            '? \'<div class="dish-photo"><img src="\' + esc(item.photo) + \'" alt="\' + esc(item.name) + \'" loading="lazy" width="1200" height="900" /></div>\'',
            MENU_JS,
        )
        self.assertIn(
            ': \'<div class="dish-photo no-photo" aria-hidden="true"><span>\' + esc(item.code) + "</span></div>";',
            MENU_JS,
        )
        self.assertIn(
            'var note = item.note ? \'<p class="dish-note">\' + esc(item.note) + "</p>" : "";',
            MENU_JS,
        )
        self.assertIn('el === btn ? "true" : "false"', MENU_JS)
        self.assertIn('state.veg ? "true" : "false"', MENU_JS)
        self.assertIn('on ? "true" : "false"', MENU_JS)
        self.assertNotIn('? "false"', MENU_JS)
        self.assertNotIn("item.price ?", MENU_JS)
        self.assertNotIn("item.href ?", MENU_JS)
        self.assertNotIn("hash ?", MENU_JS)

    def test_menu_logical_and_is_veg_hash_and_category_gates_only(self):
        self.assertEqual(MENU_JS.count("&&"), 3)
        self.assertIn(
            'if (state.veg && item.tags.indexOf("veg") === -1) return false;',
            MENU_JS,
        )
        self.assertIn(
            'if (state.cat !== "all" && state.cat !== cat.id) return;',
            MENU_JS,
        )
        self.assertIn(
            "if (hash && cats.some(function (c) { return c.id === hash; })) {",
            MENU_JS,
        )
        self.assertNotIn("item.photo &&", MENU_JS)
        self.assertNotIn("item.href &&", MENU_JS)
        self.assertNotIn("&& item.price", MENU_JS)
        self.assertNotIn("hash || cats", MENU_JS)
        self.assertNotIn("|| hash", MENU_JS)
        self.assertNotIn("state.cat ||", MENU_JS)
        self.assertNotIn("&& true", MENU_JS)

    def test_menu_plus_equals_are_tags_shown_and_section_html_only(self):
        self.assertEqual(
            re.findall(r"(\w+) \+=", MENU_JS),
            ["tags", "tags", "shown", "html", "html", "html", "html", "html"],
        )
        self.assertIn(
            'if (item.tags.indexOf("veg") !== -1) tags += \'<span class="tag tag-veg">Vegetarian</span>\';',
            MENU_JS,
        )
        self.assertIn(
            'if (item.tags.indexOf("spicy") !== -1) tags += \'<span class="tag tag-spicy">Spicy</span>\';',
            MENU_JS,
        )
        self.assertIn("shown += items.length;", MENU_JS)
        self.assertIn(
            'html += \'<section class="menu-section" id="\' + esc(cat.id) + \'">\';',
            MENU_JS,
        )
        self.assertIn(
            'html += "<h2>" + esc(cat.label) + " <span>" + items.length + "</span></h2>";',
            MENU_JS,
        )
        self.assertIn("html += '<div class=\"menu-grid\">';", MENU_JS)
        self.assertIn('html += items.map(card).join("");', MENU_JS)
        self.assertIn('html += "</div></section>";', MENU_JS)
        self.assertNotIn("innerHTML +=", MENU_JS)
        self.assertNotIn("state.q +=", MENU_JS)
        self.assertNotIn("hash +=", MENU_JS)
        self.assertNotIn("html += item.", MENU_JS)
        self.assertNotIn("html += hash", MENU_JS)
        self.assertNotIn("++", MENU_JS)

    def test_menu_negation_is_boot_empty_and_control_guards_only(self):
        self.assertEqual(MENU_JS.count("if (!"), 5)
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)
        self.assertIn("if (!state.q) return true;", MENU_JS)
        self.assertIn("if (!items.length) return;", MENU_JS)
        self.assertIn("if (!shown) {", MENU_JS)
        self.assertIn("if (!btn) return;", MENU_JS)
        self.assertIn("state.veg = !state.veg;", MENU_JS)
        self.assertNotIn("if (!hash)", MENU_JS)
        self.assertNotIn("if (!item)", MENU_JS)
        self.assertNotIn("if (!item.", MENU_JS)
        self.assertNotIn("if (!cats)", MENU_JS)
        self.assertNotIn("if (!chips)", MENU_JS)
        self.assertNotIn("if (!search)", MENU_JS)
        self.assertNotIn("if (!state.cat)", MENU_JS)

    def test_menu_has_no_bitwise_void_typeof_or_delete(self):
        self.assertNotIn("typeof ", MENU_JS)
        self.assertNotIn("instanceof", MENU_JS)
        self.assertNotIn("void ", MENU_JS)
        self.assertNotIn("delete ", MENU_JS)
        self.assertNotIn("<<", MENU_JS)
        self.assertNotIn(">>", MENU_JS)
        self.assertNotIn(" & ", MENU_JS)
        self.assertNotIn(" | ", MENU_JS)
        self.assertNotIn(" ^ ", MENU_JS)
        self.assertNotIn("&=", MENU_JS)
        self.assertNotIn("|=", MENU_JS)
        self.assertNotIn("^=", MENU_JS)
        self.assertNotIn("~", MENU_JS)
        self.assertNotIn(" in ", MENU_JS)

    def test_menu_has_no_try_catch_throw_or_debugger(self):
        self.assertNotIn("try {", MENU_JS)
        self.assertNotIn("try{", MENU_JS)
        self.assertNotIn("catch (", MENU_JS)
        self.assertNotIn("catch(", MENU_JS)
        self.assertNotIn("throw ", MENU_JS)
        self.assertNotIn("debugger", MENU_JS)
        self.assertNotIn("finally {", MENU_JS)
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)
        self.assertIn("if (!btn) return;", MENU_JS)
        self.assertIn("if (!items.length) return;", MENU_JS)
        self.assertNotIn("catch (e)", MENU_JS)

    def test_menu_has_no_this_arguments_or_prototype_writes(self):
        self.assertNotIn("this.", MENU_JS)
        self.assertNotIn("this[", MENU_JS)
        self.assertNotIn("arguments", MENU_JS)
        self.assertNotIn("__proto__", MENU_JS)
        self.assertNotIn("prototype", MENU_JS)
        self.assertNotIn("Object.setPrototypeOf", MENU_JS)
        self.assertNotIn("Object.assign", MENU_JS)
        self.assertNotIn("Object.defineProperty", MENU_JS)
        self.assertNotIn("Reflect.", MENU_JS)
        self.assertNotIn("Proxy(", MENU_JS)
        self.assertNotIn("window.DEAR_SAIGON_MENU =", MENU_JS)
        self.assertIn("window.DEAR_SAIGON_MENU", MENU_JS)

    def test_menu_item_property_reads_are_exactly_the_allowlisted_fields(self):
        self.assertEqual(
            re.findall(r"item\.(\w+)", MENU_JS),
            [
                "tags",
                "code",
                "name",
                "note",
                "photo",
                "photo",
                "name",
                "code",
                "tags",
                "tags",
                "note",
                "note",
                "code",
                "code",
                "name",
            ],
        )
        self.assertEqual(
            set(re.findall(r"item\.(\w+)", MENU_JS)),
            {"tags", "code", "name", "note", "photo"},
        )
        for banned in (
            "item.price",
            "item.href",
            "item.url",
            "item.src",
            "item.html",
            "item.onclick",
            "item.sku",
            "item.innerHTML",
            "item.description",
        ):
            self.assertNotIn(banned, MENU_JS, banned)
        self.assertIn('item.tags.indexOf("veg")', MENU_JS)
        self.assertIn("esc(item.photo)", MENU_JS)
        self.assertIn("esc(item.name)", MENU_JS)
        self.assertIn("esc(item.code)", MENU_JS)
        self.assertIn("esc(item.note)", MENU_JS)

    def test_menu_cat_property_reads_are_exactly_id_label_and_items(self):
        self.assertEqual(
            re.findall(r"cat\.(\w+)", MENU_JS),
            ["id", "items", "id", "label"],
        )
        self.assertIn("state.cat !== cat.id", MENU_JS)
        self.assertIn("var items = cat.items.filter(matches);", MENU_JS)
        self.assertIn("esc(cat.id)", MENU_JS)
        self.assertIn("esc(cat.label)", MENU_JS)
        self.assertNotIn("cat.price", MENU_JS)
        self.assertNotIn("cat.href", MENU_JS)
        self.assertNotIn("cat.url", MENU_JS)
        self.assertNotIn("cat.html", MENU_JS)
        self.assertNotIn("cat.items.map", MENU_JS)
        self.assertNotIn("cat.label.toLowerCase", MENU_JS)

    def test_menu_state_property_reads_are_exactly_cat_q_veg(self):
        self.assertEqual(
            re.findall(r"state\.(\w+)", MENU_JS),
            [
                "veg",
                "q",
                "q",
                "cat",
                "cat",
                "cat",
                "q",
                "veg",
                "veg",
                "veg",
                "veg",
                "cat",
            ],
        )
        self.assertEqual(set(re.findall(r"state\.(\w+)", MENU_JS)), {"cat", "q", "veg"})
        self.assertIn('var state = { cat: "all", q: "", veg: false };', MENU_JS)
        self.assertNotIn("state.price", MENU_JS)
        self.assertNotIn("state.hash", MENU_JS)
        self.assertNotIn("state.href", MENU_JS)
        self.assertNotIn("state.html", MENU_JS)
        self.assertNotIn("state.token", MENU_JS)

    def test_menu_returns_are_escape_match_and_markup_only(self):
        self.assertEqual(MENU_JS.count("return "), 7)
        self.assertEqual(MENU_JS.count("return;"), 4)
        self.assertIn(
            'return String(s || "").replace(/[&<>"\']/g, function (c) {',
            MENU_JS,
        )
        self.assertIn('return ({ "&": "&amp;"', MENU_JS)
        self.assertIn("return false;", MENU_JS)
        self.assertIn("return true;", MENU_JS)
        self.assertIn("return hay.indexOf(state.q) !== -1;", MENU_JS)
        self.assertIn("return c.id === hash;", MENU_JS)
        self.assertIn(
            '\'<article class="dish" id="\' + esc(item.code.toLowerCase()) + \'">\'',
            MENU_JS,
        )
        self.assertIn("if (!root || !window.DEAR_SAIGON_MENU) return;", MENU_JS)
        self.assertIn(
            'if (state.cat !== "all" && state.cat !== cat.id) return;',
            MENU_JS,
        )
        self.assertIn("if (!items.length) return;", MENU_JS)
        self.assertIn("if (!btn) return;", MENU_JS)
        self.assertNotIn("return item.price", MENU_JS)
        self.assertNotIn("return fetch", MENU_JS)
        self.assertNotIn("return location", MENU_JS)
        self.assertNotIn("return item.html", MENU_JS)


if __name__ == "__main__":
    unittest.main()


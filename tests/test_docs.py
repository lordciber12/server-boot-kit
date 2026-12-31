"""The documentation only points at files that exist, and says the things it must say."""
import glob
import os
import re
import unittest
import xml.dom.minidom

from . import helpers

ROOT = os.path.dirname(helpers.SRC)
DOCS = ["README.md", "README.es.md", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md",
        "docs/HOW_IT_WORKS.md", "docs/PACKAGING.md"]
_MD = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_HTML = re.compile(r"""(?:src|href)=["']([^"']+)["']""")


def read(rel):
    with open(os.path.join(ROOT, *rel.split("/")), encoding="utf-8") as fh:
        return fh.read()


def local_targets(text):
    """Relative file targets of Markdown links/images and HTML src/href (anchors stripped)."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)           # code blocks are examples, not links
    out = []
    for target in _MD.findall(text) + _HTML.findall(text):
        if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#)", target, re.I):
            continue                                            # http(s):, mailto:, anchors
        out.append(target.split("#", 1)[0])
    return [t for t in out if t]


class LinkTests(unittest.TestCase):
    def test_link_extractor(self):
        text = '![a](x/y.png) [b](https://e.com/z) [c](#top) [d](f.md#sec) <img src="i.png"> ```\n[e](no.md)\n```'
        self.assertEqual(local_targets(text), ["x/y.png", "f.md", "i.png"])

    def test_every_doc_exists(self):
        for rel in DOCS + ["LICENSE", "ci/FUNDING.yml.example", "ci/github-workflows/tests.yml"]:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, *rel.split("/"))), rel)

    def test_docs_reference_only_existing_files(self):
        for rel in DOCS:
            base = os.path.dirname(os.path.join(ROOT, *rel.split("/")))
            targets = local_targets(read(rel))
            for target in targets:
                path = os.path.normpath(os.path.join(base, target))
                self.assertTrue(os.path.exists(path), "%s links to missing %s" % (rel, target))
                self.assertTrue(path.startswith(ROOT), "%s links outside the repository: %s" % (rel, target))

    def test_readmes_have_links_and_images(self):
        for rel in ("README.md", "README.es.md"):
            targets = local_targets(read(rel))
            self.assertIn("assets/logo.png", targets)
            self.assertGreater(len(targets), 20, rel)

    def test_readmes_link_each_other(self):
        self.assertIn("README.es.md", local_targets(read("README.md")))
        self.assertIn("README.md", local_targets(read("README.es.md")))

    def test_readmes_embed_every_screenshot_and_mockup(self):
        shots = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "docs", "screenshots", "*.png")))
        mocks = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "docs", "mockups", "*.svg")))
        self.assertEqual(len(shots), 7)
        self.assertEqual(len(mocks), 7)
        for rel in ("README.md", "README.es.md"):
            targets = local_targets(read(rel))
            for n in shots:
                self.assertIn("docs/screenshots/" + n, targets, rel)
            for n in mocks:
                self.assertIn("docs/mockups/" + n, targets, rel)


class MockupTests(unittest.TestCase):
    def test_mockups_are_valid_xml_and_labelled(self):
        for path in glob.glob(os.path.join(ROOT, "docs", "mockups", "*.svg")):
            xml.dom.minidom.parse(path)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("MOCKUP / ILLUSTRATION", text, path)
            self.assertIn("not a screenshot", text, path)

    def test_readme_labels_images(self):
        en, es = read("README.md"), read("README.es.md")
        self.assertIn("mockup / illustration, not a screenshot", en)
        self.assertIn("maqueta / ilustración, no es una captura", es)
        self.assertEqual(en.count("![screenshot"), 7)
        self.assertEqual(es.count("![captura"), 7)


class ContentTests(unittest.TestCase):
    def test_no_invented_donation_or_account_links(self):
        for rel in ("README.md", "README.es.md", "ci/FUNDING.yml.example"):
            text = read(rel).lower()
            for bad in ("github.com/sponsors", "ko-fi.com", "paypal.me", "paypal.com"):
                self.assertNotIn(bad, text, "%s contains %s" % (rel, bad))
        for rel in ("README.md", "README.es.md"):
            for name in ("GitHub Sponsors", "Ko-fi", "PayPal"):
                self.assertRegex(read(rel), name + r": \*\*TODO\*\*")
        for line in read("ci/FUNDING.yml.example").splitlines():
            self.assertTrue(not line.strip() or line.lstrip().startswith("#"), line)   # nothing active

    def test_every_subcommand_is_documented(self):
        from server_boot_kit import cli
        parser = cli._build_parser()
        subs = [a for a in parser._actions if getattr(a, "choices", None) and a.dest == "command"][0].choices
        self.assertGreaterEqual(len(subs), 8)
        for rel in ("README.md", "README.es.md"):
            text = read(rel)
            for name in subs:
                self.assertIn("server-boot-kit " + name, text, "%s misses `%s`" % (rel, name))

    def test_sections_present(self):
        for rel, heads in (("README.md", ("## Safety model", "## Verified vs NOT verified", "## Prior art",
                                          "## Roadmap", "## Support the project", "## CI note")),
                           ("README.es.md", ("## Modelo de seguridad", "## Verificado vs NO verificado",
                                             "## Trabajos previos", "## Hoja de ruta", "## Apoya el proyecto",
                                             "## Nota sobre CI"))):
            text = read(rel)
            for h in heads:
                self.assertIn(h, text, rel)

    def test_changelog_has_release_entry(self):
        from server_boot_kit import __version__
        self.assertRegex(read("CHANGELOG.md"), r"(?m)^## \[%s\] - \d{4}-\d{2}-\d{2}" % re.escape(__version__))


if __name__ == "__main__":
    unittest.main()

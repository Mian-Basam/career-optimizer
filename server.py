#!/usr/bin/env python3
"""
LinkedIn & Resume Optimizer - local server.

Runs on your own machine (127.0.0.1 only), serves the web UI and forwards
requests to whichever LLM provider you choose. Standard library only:
no pip install needed. Requires Python 3.8+.

    python server.py            # opens http://127.0.0.1:8765
    python server.py --port 9000 --no-browser
"""
import argparse
import base64
import errno
import io
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
import zipfile
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape as xml_escape

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PROMPTS = os.path.join(HERE, "prompts.json")
USER_PROMPTS = os.path.join(HERE, "prompts.user.json")
INDEX = os.path.join(HERE, "index.html")

# kind "openai" = OpenAI-compatible /chat/completions, "anthropic" = Messages API
PROVIDERS = [
    {"id": "openai", "name": "OpenAI", "kind": "openai", "base": "https://api.openai.com/v1", "env": "OPENAI_API_KEY", "key": True},
    {"id": "anthropic", "name": "Anthropic (Claude)", "kind": "anthropic", "base": "https://api.anthropic.com/v1", "env": "ANTHROPIC_API_KEY", "key": True},
    {"id": "gemini", "name": "Google Gemini", "kind": "openai", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "env": "GEMINI_API_KEY", "key": True},
    {"id": "groq", "name": "Groq", "kind": "openai", "base": "https://api.groq.com/openai/v1", "env": "GROQ_API_KEY", "key": True},
    {"id": "openrouter", "name": "OpenRouter (hundreds of models)", "kind": "openai", "base": "https://openrouter.ai/api/v1", "env": "OPENROUTER_API_KEY", "key": True},
    {"id": "mistral", "name": "Mistral", "kind": "openai", "base": "https://api.mistral.ai/v1", "env": "MISTRAL_API_KEY", "key": True},
    {"id": "deepseek", "name": "DeepSeek", "kind": "openai", "base": "https://api.deepseek.com", "env": "DEEPSEEK_API_KEY", "key": True},
    {"id": "xai", "name": "xAI (Grok)", "kind": "openai", "base": "https://api.x.ai/v1", "env": "XAI_API_KEY", "key": True},
    {"id": "together", "name": "Together AI", "kind": "openai", "base": "https://api.together.xyz/v1", "env": "TOGETHER_API_KEY", "key": True},
    {"id": "perplexity", "name": "Perplexity", "kind": "openai", "base": "https://api.perplexity.ai", "env": "PERPLEXITY_API_KEY", "key": True},
    {"id": "ollama", "name": "Ollama (local, free)", "kind": "openai", "base": "http://localhost:11434/v1", "env": "", "key": False},
    {"id": "lmstudio", "name": "LM Studio (local, free)", "kind": "openai", "base": "http://localhost:1234/v1", "env": "", "key": False},
    {"id": "custom", "name": "Custom (any OpenAI-compatible URL)", "kind": "openai", "base": "", "env": "", "key": False},
]
BY_ID = {p["id"]: p for p in PROVIDERS}
TIMEOUT = 300
MAX_BODY = 20_000_000          # an uploaded file arrives base64-encoded
MAX_UPLOAD = 10_000_000        # decoded file size
PORT_TRIES = 20

# Stop reasons that mean "the reply hit the token limit".
TRUNCATED = {"length", "max_tokens", "MAX_TOKENS"}
# Upstream HTTP codes that will fail the same way for every prompt in a run.
FATAL_HTTP = {401, 402, 403, 404}


class ConfigError(ValueError):
    """A settings problem (key, model, URL) that affects every request."""


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve(body):
    """Return (provider, base_url, api_key) for a request body."""
    p = BY_ID.get(body.get("provider") or "")
    if not p:
        raise ConfigError("Unknown provider")
    base = (body.get("baseUrl") or "").strip() or p["base"]
    if not base:
        raise ConfigError("Enter a base URL for the custom provider")
    key = (body.get("apiKey") or "").strip() or (os.environ.get(p["env"], "") if p["env"] else "")
    if p["key"] and not key:
        raise ConfigError(f"Add your {p['name']} API key in Settings" + (f" (or set {p['env']})" if p["env"] else ""))
    return p, base.rstrip("/"), key


def headers_for(p, key):
    h = {"Content-Type": "application/json", "User-Agent": "career-optimizer/1.0"}
    if p["kind"] == "anthropic":
        h["x-api-key"] = key
        h["anthropic-version"] = "2023-06-01"
    elif key:
        h["Authorization"] = "Bearer " + key
    if p["id"] == "openrouter":
        h["HTTP-Referer"] = "http://127.0.0.1"
        h["X-Title"] = "LinkedIn and Resume Optimizer"
    return h


def http_error_text(e):
    try:
        raw = e.read().decode("utf-8", "replace")
        j = json.loads(raw)
        err = j.get("error", j)
        if isinstance(err, dict):
            return err.get("message") or json.dumps(err)[:500]
        if isinstance(err, list) and err:
            return str(err[0])[:500]
        return str(err)[:500]
    except Exception:
        return f"HTTP {e.code}"


def cut_off_note(max_tokens):
    return (f"\n\n**[Cut off: the reply reached the Max output tokens limit ({max_tokens}). "
            "Raise it in Model and API keys, then run this one again.]**")


# ---------- streamed reply parsing ----------

def parse_event(p, ev):
    """Return (text, stop_reason) for one streamed event. stop_reason is None until the end."""
    if ev.get("error"):
        err = ev["error"]
        raise RuntimeError(err.get("message") if isinstance(err, dict) else str(err))
    if p["kind"] == "anthropic":
        t = ev.get("type")
        if t == "content_block_delta":
            return (ev.get("delta") or {}).get("text") or "", None
        if t == "message_delta":
            return "", (ev.get("delta") or {}).get("stop_reason")
        return "", None
    ch = (ev.get("choices") or [{}])[0]
    d = ch.get("delta") or {}
    c = d.get("content")
    if isinstance(c, list):  # some providers send content parts
        c = "".join(x.get("text", "") for x in c if isinstance(x, dict))
    return c or "", ch.get("finish_reason")


def parse_full(p, j):
    """Return (text, stop_reason) for a non-streamed reply."""
    if p["kind"] == "anthropic":
        text = "".join(b.get("text", "") for b in j.get("content", []) if isinstance(b, dict))
        return text, j.get("stop_reason")
    ch = (j.get("choices") or [{}])[0]
    return (ch.get("message") or {}).get("content") or "", ch.get("finish_reason")


# ---------- reading uploaded files ----------

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _run_text(el, nested):
    """Text of one paragraph; paragraphs nested inside it (text boxes) go to `nested`."""
    out = []
    for child in el:
        tag = child.tag
        if tag == W + "p":
            nested.append(child)
        elif tag == W + "t":
            out.append(child.text or "")
        elif tag == W + "tab":
            out.append("\t")
        elif tag in (W + "br", W + "cr"):
            out.append("\n")
        else:
            out.append(_run_text(child, nested))
    return "".join(out)


def _para_lines(p):
    nested = []
    text = _run_text(p, nested).strip()
    ppr = p.find(W + "pPr")
    if text and ppr is not None and ppr.find(W + "numPr") is not None:
        text = "- " + text
    lines = [text]
    for n in nested:
        lines.extend(_para_lines(n))
    return lines


def _block_lines(el):
    lines = []
    for child in el:
        if child.tag == W + "p":
            lines.extend(_para_lines(child))
        elif child.tag == W + "tbl":
            for row in child.iter(W + "tr"):
                cells = []
                for cell in row.findall(W + "tc"):
                    txt = " ".join(x for x in _block_lines(cell) if x.strip())
                    if txt:
                        cells.append(txt)
                if cells:
                    lines.append(" | ".join(cells))
            lines.append("")
        else:
            lines.extend(_block_lines(child))
    return lines


def _xml(z, name):
    info = z.getinfo(name)
    if info.file_size > 50_000_000:
        raise ValueError("That document is too large to read")
    data = z.read(info)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("That document uses a format this app can't read safely")
    return ET.fromstring(data)


def docx_to_text(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("That isn't a valid .docx file. Old .doc files need to be saved as .docx first.")
    with z:
        if "word/document.xml" not in z.namelist():
            raise ValueError("That isn't a Word .docx file")
        lines = []
        # Resumes often keep name and contact details in the page header.
        for name in sorted(n for n in z.namelist() if re.fullmatch(r"word/header\d*\.xml", n)):
            for line in _block_lines(_xml(z, name)):
                if line.strip() and line not in lines:
                    lines.append(line)
        if lines:
            lines.append("")
        lines.extend(_block_lines(_xml(z, "word/document.xml")))
    text = "\n".join(l.rstrip() for l in lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def pdf_to_text(data):
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            raise ValueError("Reading PDF files needs the free pypdf package. Run: python3 -m pip install pypdf "
                             "and restart the app. Or open the PDF, select all the text and paste it here.")
    try:
        reader = PdfReader(io.BytesIO(data))
        text = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages)
    except Exception as e:
        raise ValueError(f"Could not read that PDF: {e}")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_text(name, data):
    low = (name or "").lower()
    if low.endswith(".docx"):
        return docx_to_text(data)
    if low.endswith(".pdf"):
        return pdf_to_text(data)
    if low.endswith((".txt", ".md", ".markdown")):
        return data.decode("utf-8", "replace").strip()
    if low.endswith(".doc"):
        raise ValueError("Old .doc files can't be read. Open it in Word and save it as .docx.")
    raise ValueError("Upload a .docx, .pdf or .txt file")


# ---------- Word export ----------

_BAD_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|(?<![*\w])\*[^*\s][^*]*?\*(?!\w))")


def _runs(text, bold=False, mono=False):
    out = []
    for tok in _INLINE.split(_BAD_XML.sub("", text)):
        if not tok:
            continue
        b, i, m, t = bold, False, mono, tok
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            b, t = True, tok[2:-2]
        elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
            m, t = True, tok[1:-1]
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            i, t = True, tok[1:-1]
        props = ("<w:b/>" if b else "") + ("<w:i/>" if i else "") + \
                ('<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>' if m else "")
        rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
        out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{xml_escape(t)}</w:t></w:r>')
    return "".join(out)


def _p(text, style=None, ind=None, bold=False, mono=False):
    ppr = ""
    if style or ind:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{style}"/>' if style else "") + \
              (f'<w:ind w:left="{ind}" w:hanging="300"/>' if ind else "") + "</w:pPr>"
    return f"<w:p>{ppr}{_runs(text, bold, mono)}</w:p>"


def _table(rows):
    width = max(len(r) for r in rows)
    border = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="999999"/>'
                     for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    xml = f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{border}</w:tblBorders></w:tblPr>'
    xml += "<w:tblGrid>" + '<w:gridCol w:w="2000"/>' * width + "</w:tblGrid>"
    for ri, r in enumerate(rows):
        xml += "<w:tr>" + "".join(f"<w:tc>{_p(c, bold=ri == 0)}</w:tc>" for c in r + [""] * (width - len(r))) + "</w:tr>"
    return xml + "</w:tbl>"


def markdown_body(md):
    """Convert the small markdown subset the models produce into WordprocessingML."""
    out, tbl, code = [], [], False

    def flush():
        if tbl:
            out.append(_table(tbl))
            out.append(_p(""))
            tbl.clear()

    for raw in md.split("\n"):
        line = raw.rstrip()
        if re.match(r"^\s*```", line):
            flush()
            code = not code
            continue
        if code:
            out.append(_p(line, mono=True))
            continue
        if re.match(r"^\s*\|.*\|\s*$", line):
            cells = [c.strip() for c in line.strip()[1:-1].split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                tbl.append(cells)
            continue
        flush()
        m = re.match(r"^(#{1,6})\s+(.*)", line)
        if m:
            out.append(_p(m.group(2).replace("**", ""), "Heading2" if len(m.group(1)) <= 2 else "Heading3"))
            continue
        m = re.match(r"^(\s*)[-*•]\s+(.*)", line)
        if m:
            out.append(_p("•\t" + m.group(2), ind=360 + 360 * min(len(m.group(1)) // 2, 3)))
            continue
        m = re.match(r"^\s*(\d+)[.)]\s+(.*)", line)
        if m:
            out.append(_p(f"{m.group(1)}.\t" + m.group(2), ind=360))
            continue
        if re.match(r"^\s*(-{3,}|\*{3,})\s*$", line) or not line.strip():
            continue
        out.append(_p(line))
    flush()
    return "".join(out)


STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="40"/><w:color w:val="1240E0"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="360" w:after="120"/><w:pBdr><w:bottom w:val="single" w:sz="8" w:space="2" w:color="1240E0"/></w:pBdr><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="30"/><w:color w:val="1240E0"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="26"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="160" w:after="60"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:sz w:val="23"/></w:rPr></w:style>
</w:styles>"""

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""


def build_docx(title, parts):
    """parts: list of {"title": str, "text": markdown str}. Returns .docx bytes."""
    body = _p(title or "Optimized", "Title") + _p(date.today().strftime("%d %B %Y"))
    for part in parts:
        body += _p(str(part.get("title") or ""), "Heading1") + markdown_body(str(part.get("text") or ""))
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           + body +
           '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
           '<w:pgMar w:top="1080" w:right="1080" w:bottom="1080" w:left="1080" w:header="720" w:footer="720" w:gutter="0"/>'
           '</w:sectPr></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", ROOT_RELS)
        z.writestr("word/_rels/document.xml.rels", DOC_RELS)
        z.writestr("word/styles.xml", STYLES)
        z.writestr("word/document.xml", doc)
    return buf.getvalue()


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    server_version = "CareerOptimizer/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("  " + (fmt % args) + "\n")

    # Only answer requests addressed to this machine (blocks DNS-rebinding pages).
    def host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0].strip("[]")
        if host not in ("127.0.0.1", "localhost", "::1"):
            self.send_json({"error": "Forbidden host"}, 403)
            return False
        origin = self.headers.get("Origin")
        if origin and not any(origin.startswith(f"http://{h}") for h in ("127.0.0.1", "localhost", "[::1]")):
            self.send_json({"error": "Forbidden origin"}, 403)
            return False
        return True

    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_error_json(self, msg, code, fatal=False):
        self.send_json({"error": msg, "fatal": fatal}, code)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("Request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    # ---------- GET ----------
    def do_GET(self):
        if not self.host_ok():
            return
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            with open(INDEX, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        elif path == "/api/providers":
            out = []
            for p in PROVIDERS:
                q = {k: p[k] for k in ("id", "name", "kind", "base", "key", "env")}
                q["envKeySet"] = bool(p["env"] and os.environ.get(p["env"]))
                out.append(q)
            self.send_json(out)
        elif path == "/api/prompts":
            defaults = read_json(DEFAULT_PROMPTS)
            current = read_json(USER_PROMPTS) if os.path.exists(USER_PROMPTS) else defaults
            self.send_json({"current": current, "defaults": defaults, "customized": os.path.exists(USER_PROMPTS)})
        else:
            self.send_json({"error": "Not found"}, 404)

    # ---------- DELETE ----------
    def do_DELETE(self):
        if not self.host_ok():
            return
        if self.path == "/api/prompts":
            if os.path.exists(USER_PROMPTS):
                os.remove(USER_PROMPTS)
            self.send_json({"ok": True})
        else:
            self.send_json({"error": "Not found"}, 404)

    # ---------- POST ----------
    def do_POST(self):
        if not self.host_ok():
            return
        try:
            body = self.body()
        except Exception as e:
            return self.send_json({"error": f"Bad request: {e}"}, 400)
        if self.path == "/api/prompts":
            tmp = USER_PROMPTS + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(body, f, ensure_ascii=False, indent=2)
            os.replace(tmp, USER_PROMPTS)
            return self.send_json({"ok": True})
        if self.path == "/api/models":
            return self.models(body)
        if self.path == "/api/chat":
            return self.chat(body)
        if self.path == "/api/extract":
            return self.extract(body)
        if self.path == "/api/export/docx":
            return self.export_docx(body)
        self.send_json({"error": "Not found"}, 404)

    def extract(self, body):
        try:
            data = base64.b64decode(body.get("data") or "", validate=False)
            if len(data) > MAX_UPLOAD:
                raise ValueError("That file is over 10 MB")
            text = extract_text(body.get("name") or "", data)
        except ValueError as e:
            return self.send_json({"error": str(e)}, 400)
        except Exception as e:
            return self.send_json({"error": f"Could not read that file: {e}"}, 400)
        self.send_json({"text": text})

    def export_docx(self, body):
        parts = body.get("parts")
        if not isinstance(parts, list) or not parts:
            return self.send_json({"error": "Nothing to export"}, 400)
        try:
            data = build_docx(str(body.get("title") or "Optimized"), [p for p in parts if isinstance(p, dict)])
        except Exception as e:
            return self.send_json({"error": f"Could not build the Word file: {e}"}, 500)
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def models(self, body):
        try:
            p, base, key = resolve(body)
        except ValueError as e:
            return self.send_error_json(str(e), 400, True)
        req = urllib.request.Request(base + "/models", headers=headers_for(p, key), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return self.send_error_json(http_error_text(e), 502, e.code in FATAL_HTTP)
        except Exception as e:
            return self.send_error_json(f"Could not reach {base}: {e}", 502, True)
        items = j.get("data") or j.get("models") or []
        ids = []
        for m in items:
            mid = m.get("id") or m.get("name") if isinstance(m, dict) else str(m)
            if mid:
                ids.append(mid[7:] if mid.startswith("models/") else mid)
        self.send_json({"models": sorted(set(ids))})

    def chat(self, body):
        try:
            p, base, key = resolve(body)
        except ValueError as e:
            return self.send_error_json(str(e), 400, True)
        model = (body.get("model") or "").strip()
        if not model:
            return self.send_error_json("Choose a model in Settings", 400, True)
        system = body.get("system") or ""
        user = body.get("prompt") or ""
        max_tokens = int(body.get("maxTokens") or 4096)
        temp = body.get("temperature")

        if p["kind"] == "anthropic":
            url = base + "/messages"
            payload = {"model": model, "max_tokens": max_tokens, "stream": True,
                       "messages": [{"role": "user", "content": user}]}
            if system:
                payload["system"] = system
        else:
            url = base + "/chat/completions"
            msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
            payload = {"model": model, "messages": msgs, "stream": True}
            # OpenAI's newer models only accept max_completion_tokens.
            payload["max_completion_tokens" if p["id"] == "openai" else "max_tokens"] = max_tokens
        if temp not in (None, ""):
            payload["temperature"] = float(temp)

        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                     headers=headers_for(p, key), method="POST")
        try:
            upstream = urllib.request.urlopen(req, timeout=TIMEOUT)
        except urllib.error.HTTPError as e:
            return self.send_error_json(f"{p['name']}: {http_error_text(e)}", 502, e.code in FATAL_HTTP)
        except Exception as e:
            return self.send_error_json(f"Could not reach {base}: {e}", 502, True)

        # Stream plain-text deltas back to the browser.
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        stop = None
        try:
            with upstream:
                ctype = upstream.headers.get("Content-Type", "")
                if "event-stream" not in ctype:
                    # Provider ignored stream=true: parse a normal JSON reply.
                    text, stop = parse_full(p, json.loads(upstream.read().decode("utf-8")))
                    self.emit(text)
                else:
                    for raw in upstream:
                        line = raw.decode("utf-8", "replace").strip()
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            ev = json.loads(data)
                        except ValueError:
                            continue
                        text, reason = parse_event(p, ev)
                        if text:
                            self.emit(text)
                        if reason:
                            stop = reason
            if stop in TRUNCATED:
                self.emit(cut_off_note(max_tokens))
        except (BrokenPipeError, ConnectionResetError):
            pass  # browser pressed Stop
        except RuntimeError as e:
            self.emit(f"\n\n[Error from provider: {e}]")
        except Exception as e:
            try:
                self.emit(f"\n\n[Stream interrupted: {e}]")
            except Exception:
                pass

    def emit(self, text):
        self.wfile.write(text.encode("utf-8"))
        self.wfile.flush()


class Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets two programs share a port, which hides conflicts.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


PORT_IN_USE = {errno.EADDRINUSE, errno.EACCES, 10048, 10013}  # last two: Windows codes


def bind(port, tries=PORT_TRIES):
    """Bind to `port`, or the next free one. Returns (server, port)."""
    last = None
    for p in range(port, port + tries):
        try:
            return Server(("127.0.0.1", p), Handler), p
        except OSError as e:
            if e.errno not in PORT_IN_USE:
                raise
            last = e
    raise OSError(f"Ports {port} to {port + tries - 1} are all in use ({last}). Try --port with another number.")


def main():
    ap = argparse.ArgumentParser(description="LinkedIn & Resume Optimizer (local)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    try:
        srv, port = bind(a.port)
    except OSError as e:
        print(f"\n  Could not start: {e}\n")
        sys.exit(1)
    url = f"http://127.0.0.1:{port}"
    if port != a.port:
        print(f"\n  Port {a.port} is used by another program, so using {port} instead.")
    print(f"\n  LinkedIn & Resume Optimizer running at {url}\n  Press Ctrl+C to stop.\n")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")


if __name__ == "__main__":
    main()

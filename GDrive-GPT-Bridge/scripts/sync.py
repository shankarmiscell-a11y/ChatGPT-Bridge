#!/usr/bin/env python3
"""Incremental ChatGPT Project conversation archive synchronizer."""
import argparse, hashlib, html, json, re, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("GDrive-GPT-Bridge")

def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def git(repo, *args):
    p = subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or p.stdout.strip() or "Git command failed")
    return p.stdout.strip()

def slug(value):
    value = re.sub(r"[^\w.-]+", "-", str(value).strip(), flags=re.UNICODE).strip(".-_")
    return value[:90] or "untitled"

def as_text(value):
    if value is None: return ""
    if isinstance(value, str): return value
    if isinstance(value, list):
        out = []
        for part in value:
            if isinstance(part, str): out.append(part)
            elif isinstance(part, dict):
                text = part.get("text") or part.get("content") or part.get("caption")
                out.append(text if isinstance(text, str) else "[Attachment/payload not available in source]")
        return "\n".join(out)
    if isinstance(value, dict):
        for key in ("text", "content", "parts"):
            if key in value: return as_text(value[key])
    return str(value)

def normalize(raw):
    cid = str(raw.get("id") or raw.get("conversation_id") or "").strip()
    if not cid: raise ValueError("Conversation missing stable id")
    messages = []
    for i, msg in enumerate(raw.get("messages") or []):
        if not isinstance(msg, dict): continue
        messages.append({
            "id": str(msg.get("id") or msg.get("message_id") or f"index-{i}"),
            "role": str(msg.get("role") or msg.get("author") or "unknown"),
            "created_at": msg.get("created_at") or msg.get("timestamp"),
            "content": as_text(msg.get("content", msg.get("text")))
        })
    conv = {"id": cid, "title": str(raw.get("title") or "Untitled conversation"),
            "updated_at": raw.get("updated_at"), "messages": messages}
    packed = json.dumps(conv, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return conv, hashlib.sha256(packed.encode()).hexdigest()

def render_pdf(path, project, conv, digest, previous_hash=None):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Preformatted, KeepTogether
    except ImportError:
        raise RuntimeError("ReportLab missing. Run pip install -r GDrive-GPT-Bridge/requirements.txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Role", parent=styles["Heading3"], spaceBefore=8, spaceAfter=2))
    styles.add(ParagraphStyle(name="MetaSmall", parent=styles["Italic"], fontSize=8))
    styles.add(ParagraphStyle(name="Msg", parent=styles["BodyText"], leading=13, spaceAfter=6))
    story = [Paragraph(html.escape(conv["title"]), styles["Title"]),
             Paragraph("Project: " + html.escape(str(project.get("title") or "")), styles["Normal"]),
             Paragraph("Conversation ID: " + html.escape(conv["id"]), styles["MetaSmall"]),
             Paragraph("Exported UTC: " + now_utc() + " | SHA-256: " + digest, styles["MetaSmall"]),
             Spacer(1, 6*mm)]
    if previous_hash:
        story += [Paragraph("Revision history / Sync delta", styles["Heading2"]),
                  Paragraph("The conversation changed since the previous archive. This PDF contains the latest complete supplied state.", styles["BodyText"]),
                  Paragraph("Previous hash: " + previous_hash + "<br/>Current hash: " + digest, styles["MetaSmall"]),
                  Spacer(1, 4*mm)]
    for i, msg in enumerate(conv["messages"], 1):
        meta = "Message " + str(i) + " | " + html.escape(str(msg.get("created_at") or "timestamp unavailable")) + " | " + html.escape(msg["id"])
        story.append(KeepTogether([Paragraph(html.escape(msg["role"]), styles["Role"]),
                                   Paragraph(meta, styles["MetaSmall"])]))
        body = msg["content"] or "[Empty message]"
        for line in body.splitlines() or [""]:
            if line.startswith(("    ", "\t")):
                story.append(Preformatted(line, styles["Code"]))
            elif line:
                story.append(Paragraph(html.escape(line).replace("  ", "&nbsp;&nbsp;"), styles["Msg"]))
            else:
                story.append(Spacer(1, 3))
    doc = SimpleDocTemplate(str(path), pagesize=A4, rightMargin=18*mm, leftMargin=18*mm,
                            topMargin=17*mm, bottomMargin=17*mm, title=conv["title"])
    doc.build(story)
    if not path.exists() or path.stat().st_size < 500 or path.read_bytes()[:4] != b"%PDF":
        raise RuntimeError("Generated PDF failed validation: " + str(path))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-deletions", action="store_true")
    args = parser.parse_args()
    repo = args.repo.resolve()
    if not (repo / ".git").exists(): raise RuntimeError("Not a Git repository: " + str(repo))
    branch = git(repo, "branch", "--show-current")
    if branch != "Bridge": raise RuntimeError("Refusing branch " + branch + "; switch to Bridge.")
    if git(repo, "status", "--porcelain"): raise RuntimeError("Working tree must be clean.")
    data = json.loads(args.input.read_text(encoding="utf-8"))
    project, source = data.get("project") or {}, data.get("source") or {}
    pid = str(project.get("id") or "").strip()
    if not pid: raise RuntimeError("Input requires project.id.")
    if not isinstance(data.get("conversations"), list): raise RuntimeError("Input requires conversations array.")
    complete = source.get("complete") is True
    project_root = ROOT / slug(project.get("title") or pid)
    manifest_path = repo / project_root / "manifest.json"
    previous_manifest = {"project": {}, "conversations": {}}
    if manifest_path.exists():
        previous_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        old_pid = str((previous_manifest.get("project") or {}).get("id") or "")
        if old_pid and old_pid != pid: raise RuntimeError("Existing manifest belongs to another project.")
    previous = previous_manifest.get("conversations") or {}
    current = {}
    for raw in data["conversations"]:
        conv, digest = normalize(raw)
        if conv["id"] in current: raise RuntimeError("Duplicate conversation ID: " + conv["id"])
        current[conv["id"]] = (conv, digest)
    counts = {s: 0 for s in ("NEW","UPDATED","RENAMED","UNCHANGED","DELETED","ERROR")}
    plan = []
    for cid, (conv, digest) in current.items():
        prior = previous.get(cid) or {}
        rel = str(project_root / "chats" / (slug(conv["title"]) + "--" + slug(cid) + ".pdf"))
        old_path, old_hash = prior.get("pdf_path"), prior.get("content_hash")
        status = "NEW" if not prior else ("UPDATED" if old_hash != digest else ("RENAMED" if old_path != rel else "UNCHANGED"))
        counts[status] += 1
        plan.append((status, conv, digest, rel, old_hash, old_path))
    missing = set(previous) - set(current)
    delete_ok = complete and args.confirm_deletions
    if delete_ok: counts["DELETED"] = len(missing)
    print("Project:", project.get("title", pid), "[" + pid + "]")
    print("Project archive folder:", str(project_root) + "/")
    print("Inventory:", "complete" if complete else "partial/unknown")
    print("Counts:", ", ".join(k + "=" + str(v) for k,v in counts.items()))
    for status, conv, digest, rel, old_hash, old_path in plan:
        if status != "UNCHANGED": print(status, conv["title"], "->", rel)
    if missing and not delete_ok: print("Deletion reconciliation SKIPPED:", len(missing), "absent IDs; requires complete inventory and explicit approval.")
    if args.dry_run:
        print("DRY RUN: no files changed.")
        return 0
    new_entries, timestamp = {}, now_utc()
    for status, conv, digest, rel, old_hash, old_path in plan:
        if status == "UNCHANGED":
            new_entries[conv["id"]] = previous[conv["id"]]
            continue
        target = repo / rel
        render_pdf(target, project, conv, digest, old_hash if status == "UPDATED" else None)
        if old_path and old_path != rel and (repo / old_path).exists(): (repo / old_path).unlink()
        new_entries[conv["id"]] = {"title": conv["title"], "pdf_path": rel, "content_hash": digest,
            "source_updated_at": conv.get("updated_at"), "last_synced_at": timestamp,
            "message_count": len(conv["messages"]), "status": status}
    if delete_ok:
        for cid in missing:
            old_path = previous[cid].get("pdf_path")
            if old_path and (repo / old_path).exists(): (repo / old_path).unlink()
    manifest = {"schema_version": 1, "project": {"id": pid, "title": project.get("title")},
        "source": {"type": source.get("type", "unspecified"), "complete": complete},
        "last_successful_sync_at": timestamp, "conversations": new_entries}
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = repo / project_root / "reports" / ("sync-report-" + stamp + ".md")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# GDrive-GPT-Bridge sync report", "", "- Project: " + str(project.get("title", pid)) + " (" + pid + ")",
        "- Source: " + str(source.get("type", "unspecified")), "- Inventory completeness: " + str(complete),
        "- Branch: Bridge", "- Sync timestamp (UTC): " + timestamp, "- Conversations discovered: " + str(len(current)),
        "", "| Status | Count |", "|---|---:|"]
    lines += ["| " + k + " | " + str(v) + " |" for k,v in counts.items()]
    lines += ["", "## Changed conversations", ""]
    lines += ["- " + status + " — " + conv["title"] + " (" + conv["id"] + "): " + rel
              for status,conv,digest,rel,old_hash,old_path in plan if status != "UNCHANGED"]
    if missing and not delete_ok:
        lines += ["", "## Deletion reconciliation skipped", "", str(len(missing)) +
            " prior conversation(s) are absent. No absent PDF was deleted because completeness and explicit approval are both required."]
    if delete_ok and missing:
        lines += ["", "## Deletions performed", ""] + ["- " + cid for cid in sorted(missing)]
    lines += ["", "## Notes", "", "- Changed PDFs are regenerated from the latest supplied state.",
        "- Attachments are not embedded unless their content is present in the input inventory.",
        "- The complete flag is trusted only as an assertion from the authorised source.", ""]
    report_path.write_text("\n".join(lines), encoding="utf-8")
    git(repo, "add", str(project_root))
    if git(repo, "diff", "--cached", "--name-only"):
        git(repo, "commit", "-m", "Sync ChatGPT Project archive: " + str(project.get("title", pid)))
        print("Commit:", git(repo, "rev-parse", "HEAD"))
    else:
        print("No changes to commit.")
    print("Report:", report_path.relative_to(repo))
    print("Push is intentionally manual; review and push through your authenticated Git remote.")
    return 0

if __name__ == "__main__":
    try: raise SystemExit(main())
    except Exception as exc:
        print("ERROR:", exc, file=sys.stderr)
        raise SystemExit(1)

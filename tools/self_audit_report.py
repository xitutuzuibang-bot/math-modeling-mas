"""Render an audit ledger without claiming validation or signing its outputs."""
import hashlib
import html
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile
from xml.sax.saxutils import escape

try:
    from .self_audit import check_audit, summarize_findings
except ImportError:
    from self_audit import check_audit, summarize_findings


WRITING_DIMENSIONS = ('词汇', '句式', '段落', '逻辑', '作者判断', '数据表述', '图表', '结构', '引用', '整体')
REPORT_NAMES = {'md': 'audit.md', 'html': 'audit.html', 'docx': 'audit.docx',
                'word_pdf': 'audit-word.pdf', 'html_pdf': 'audit-html.pdf'}
RETAINED_SOURCE_NAMES = {'word_pdf': ('docx', 'audit-word-source.docx'),
                         'html_pdf': ('html', 'audit-html-source.html')}


def content_digest(audit):
    payload = {k: v for k, v in audit.items() if k != 'artifacts'}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def _sections(root, audit, *, expected_skill_lock_sha256=None):
    validation = check_audit(root, audit, expected_skill_lock_sha256=expected_skill_lock_sha256,
                             verify_artifacts=False)
    findings = {f.get('id'): f for f in audit.get('findings', []) if isinstance(f, dict) and f.get('id')}
    summary = summarize_findings(audit)
    summary['by_status'] = dict(sorted(summary['by_status'].items()))
    status_names = {'pass':'通过', 'issue':'存在问题', 'pending':'待核实', 'not_applicable':'不适用', 'reviewed':'已审查', 'partial':'部分审查', 'missing':'缺失', 'unread':'未阅读', 'unknown':'未知'}
    confidence_names = {'high':'高','medium':'中','low':'低','unknown':'未知'}
    categories = {'paper':'论文','problem':'题目','attachments':'附件','code':'代码','results':'结果'}
    def detail(f):
        status = f.get('status', '')
        confidence = f.get('confidence', '')
        return (f"{f.get('id','')}｜优先级 {f.get('priority','')}｜状态 {status_names.get(status,status)} ({status})｜位置 {f.get('location','')}｜"
                f"检查项 {', '.join(f.get('check_ids', []))}｜摘录 {f.get('excerpt','')}｜依据 {f.get('basis','')}｜影响 {f.get('impact','')}｜整改 {f.get('action','')}｜"
                f"置信度 {confidence_names.get(confidence,confidence)} ({confidence})｜关闭证据 {f.get('closure_evidence','')}")
    scope = []
    for key, label in (('inputs','输入'),('coverage','覆盖')):
        for item in audit.get(key, []):
            status = item.get('status','')
            scope.append(f"{label}：{categories.get(item.get('kind'),item.get('kind',''))}，{status_names.get(status,status)} ({status})；原因：{item.get('reason','')}；证据：{item.get('evidence','')}")
    for item in audit.get('requirements', []):
        scope.append(f"要求 {item.get('requirement_id','')}：{item.get('content','')}；口径：{item.get('measure','')}；依据类型：{item.get('basis','')}；来源：{item.get('source','')}；结果：{status_names.get(item.get('result'),item.get('result',''))} ({item.get('result','')})")
    def paper_key(f):
        order = f.get('paper_order')
        if type(order) in (int, float):
            return (0, order, (), str(f['id']))
        location = str(f.get('location', ''))
        natural = tuple((1, int(x)) if x.isdigit() else (0, x.casefold()) for x in re.split(r'(\d+)', location))
        return (1, 0, natural, str(f['id']))
    paper = sorted(findings.values(), key=paper_key)
    priority = sorted(findings.values(), key=lambda f: (str(f.get('priority','P9')), str(f.get('location','')), str(f['id'])))
    incomplete = [f"{c.get('id')}: {c.get('status')}" for c in audit.get('checks', []) if c.get('status') != 'pass']
    incomplete += [f"{key}/{x.get('kind')}: {x.get('status')} {x.get('reason','')}" for key in ('inputs','coverage') for x in audit.get(key, []) if x.get('status') not in ('reviewed','not_applicable')]
    incomplete += validation['errors'] + validation['pending_checks'] + validation['release_blockers']
    incomplete = list(dict.fromkeys(incomplete))
    incomplete = ['；'.join(incomplete[i:i+5]) for i in range(0, len(incomplete), 5)]
    checks = [x for x in audit.get('checks', []) if isinstance(x, dict)]
    modules = []
    for letter in 'ABCDEF':
        rows = [x for x in checks if str(x.get('id','')).startswith(letter)]
        counts = {key: sum(x.get('status') == key for x in rows) for key in ('pass','issue','pending','not_applicable')}
        modules.append(f"模块 {letter}：" + ('；'.join(f"{status_names[key]} {value}项" for key, value in counts.items()) if rows else '未记录'))
    review = audit.get('review', {})
    writing = review.get('writing_dimensions', [])
    if not isinstance(writing, list): writing = []
    modules.append('写作维度：按台账记录展示，字段不完整时保持待核实。')
    for dimension in WRITING_DIMENSIONS:
        entries = [x for x in writing if isinstance(x, dict) and x.get('dimension') == dimension]
        if not entries:
            modules.append(f'{dimension}：未记录，待核实')
            continue
        for entry in entries:
            declared = entry.get('status', '')
            evidence_list = entry.get('evidence', [])
            valid = declared in ('pass','issue','pending','not_applicable') and isinstance(evidence_list, list) and bool(evidence_list) and all(isinstance(v,str) and v.strip() for v in evidence_list) and isinstance(entry.get('reason'),str) and bool(entry['reason'].strip())
            rendered_status = status_names.get(declared, declared) if valid else '待核实'
            evidence_text = '、'.join(evidence_list) if isinstance(evidence_list,list) and all(isinstance(v,str) for v in evidence_list) else ''
            modules.append(f'{dimension}：{rendered_status} ({declared or "未记录"})；证据：{evidence_text or "未记录"}；说明：{entry.get("reason", "") or "未记录"}')
    modules += [f"{x.get('id','')}：{status_names.get(x.get('status'),x.get('status',''))} ({x.get('status','')})；证据：{', '.join(x.get('evidence', []))}；说明：{x.get('reason','')}" for x in checks]
    review = audit.get('review', {})
    evidence = [f"审查文件：{x.get('path','')}；SHA-256：{x.get('sha256','')}" for x in review.get('files', []) if isinstance(x,dict)]
    for key, label in (('methods','方法'), ('runs','运行记录')):
        records = review.get(key, [])
        if not isinstance(records, list) or not records:
            coverage = review.get('run_coverage')
            if key == 'runs' and isinstance(coverage, dict) and coverage.get('status') == 'not_applicable':
                evidence.append(f'{label}：不适用；说明：{coverage.get("reason", "")}；证据：{coverage.get("evidence", "")}')
            else:
                evidence.append(f'{label}：未记录')
            continue
        for record in records:
            if not isinstance(record, dict):
                evidence.append(f'{label}：记录无效，待核实')
                continue
            refs = record.get('evidence', [])
            refs_text = '、'.join(refs) if isinstance(refs,list) and all(isinstance(v,str) for v in refs) else ''
            evidence.append(f'{label}：{record.get("description", "") or "未记录"}；证据：{refs_text or "未记录"}')
    evidence += [f"人工审查记录：{review.get('human_review',{}).get('status','pending')}；证据：{review.get('human_review',{}).get('evidence','')}"]
    evidence += ['未检查与待核实：'] + (incomplete or ['未记录待核实项；不代表审查结论正确。'])
    conclusion = ('台账结论: 台账证据检查通过，最终交付另行复核。' if validation['passed']
                  else '台账结论: 台账证据有未通过或待核实项，需复核。')
    return [
        ('审查概况及审查范围与要求', [f"模式: { {'precheck':'预检','full':'完整自查'}.get(audit.get('mode'),audit.get('mode','unknown')) } ({audit.get('mode','unknown')})", '结构检查: ' + ('passed' if validation['passed'] else '未通过或待核实'), f"唯一问题数: {summary['total']}", '优先级计数: ' + '；'.join(f'{k} {v}项' for k,v in summary['by_priority'].items()), '状态计数: ' + '；'.join(f'{status_names.get(k,k)} ({k}) {v}项' for k,v in summary['by_status'].items()), conclusion, '结构检查不证明数学结论或审核独立性。', '审查内容 SHA-256：' + content_digest(audit), '调用方提供的技能锁 SHA-256：' + (expected_skill_lock_sha256 or '未提供')] + (scope or ['范围未记录'])),
        ('论文顺序的问题详情', [detail(f) for f in paper] or ['无已记录问题']),
        ('六模块与写作维度汇总', modules),
        ('优先级顺序整改清单', [detail(f) for f in priority] or ['无已记录问题']),
        ('证据与方法附录：未检查与待核实', evidence)]

def _html_document(sections):
    body = ''.join('<section><h2>' + html.escape(title) + '</h2>' +
                   ''.join('<p>' + html.escape(str(line)) + '</p>' for line in lines) + '</section>'
                   for title, lines in sections)
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>自查报告</title><style>body{font-family:Arial,sans-serif;max-width:52em;margin:2em auto;line-height:1.6}p{overflow-wrap:anywhere}h2{break-after:avoid}@media print{body{margin:0;max-width:none}section{break-inside:auto}p{break-inside:avoid}@page{size:A4;margin:25mm}}</style><h1>自查报告</h1>' + body + '</html>'


def _docx_parts(sections):
    paragraphs = ['<w:p><w:pPr><w:keepNext/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="36"/></w:rPr><w:t>自查报告</w:t></w:r></w:p>']
    for title, lines in sections:
        paragraphs.append('<w:p><w:pPr><w:keepNext/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="28"/></w:rPr><w:t>' + escape(title) + '</w:t></w:r></w:p>')
        for line in lines:
            paragraphs.append('<w:p><w:r><w:t xml:space="preserve">' + escape(line) + '</w:t></w:r></w:p>')
    body = ''.join(paragraphs)
    document = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + body + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417"/></w:sectPr></w:body></w:document>'
    return {
        '[Content_Types].xml': '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        '_rels/.rels': '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        'word/document.xml': document,
    }


def _docx(path, sections):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, contents in _docx_parts(sections).items():
            z.writestr(name, contents)


def _word_pdf(docx, pdf):
    if os.name != 'nt':
        raise RuntimeError('Microsoft Word COM is unavailable on this platform')
    shell = shutil.which('powershell') or shutil.which('pwsh')
    if not shell: raise RuntimeError('PowerShell unavailable for Word COM')
    script = "$ErrorActionPreference='Stop'; $w=New-Object -ComObject Word.Application; try {$w.Visible=$false; $d=$w.Documents.Open($env:MM_REPORT_SOURCE, $false, $true); try {$d.ExportAsFixedFormat($env:MM_REPORT_OUTPUT,17); Write-Output $w.Version} finally {$d.Close(0)}} finally {$w.Quit()}"
    env = dict(os.environ, MM_REPORT_SOURCE=str(docx), MM_REPORT_OUTPUT=str(pdf))
    p = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-Command', script], env=env, capture_output=True, text=True, timeout=120)
    if p.returncode or not pdf.is_file() or not pdf.stat().st_size: raise RuntimeError('Word PDF conversion failed: ' + p.stderr.strip())
    return 'Microsoft Word ' + p.stdout.strip(), 'docx'


def _html_pdf(source, pdf):
    edge = shutil.which('msedge') or shutil.which('msedge.exe')
    if not edge and os.name == 'nt':
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe') as k: edge = winreg.QueryValue(k, None)
                break
            except OSError: pass
    if not edge: raise RuntimeError('Microsoft Edge executable unavailable')
    with tempfile.TemporaryDirectory(prefix='audit-edge-', ignore_cleanup_errors=True) as profile:
        p = subprocess.run([edge,'--headless','--disable-gpu','--no-first-run','--no-pdf-header-footer',f'--user-data-dir={profile}',f'--print-to-pdf={pdf}',source.as_uri()], capture_output=True, timeout=120)
    if p.returncode or not pdf.is_file() or not pdf.stat().st_size: raise RuntimeError('Edge HTML PDF conversion failed')
    version = subprocess.run([edge,'--version'], capture_output=True, text=True, timeout=15).stdout.strip()
    return version or 'Microsoft Edge (version unavailable)', 'html'


def render_audit(root: Path, audit: dict, output_dir: str, formats: list[str], *, expected_skill_lock_sha256=None) -> dict:
    root = Path(root).resolve()
    out = (root / output_dir).resolve()
    if not out.is_relative_to(root) or out == root: raise ValueError('output directory must be inside run root')
    reviewed = {(root / x['path']).resolve() for x in audit.get('review', {}).get('files', []) if isinstance(x, dict) and isinstance(x.get('path'), str)}
    outputs = audit.get('review', {}).get('outputs', {})
    protected = reviewed | {(root / outputs[key]).resolve() for key in ('ledger', 'manifest')
                            if isinstance(outputs.get(key), str)}
    for name in (*REPORT_NAMES.values(), *(name for _, name in RETAINED_SOURCE_NAMES.values())):
        path = out / name
        if path.resolve() != path or path in protected:
            raise ValueError('report cannot alias another file or overwrite an audit dependency')
    out.mkdir(parents=True, exist_ok=True)
    sections = _sections(root, audit, expected_skill_lock_sha256=expected_skill_lock_sha256)
    digest = content_digest(audit)
    generated, missing = [], []
    with tempfile.TemporaryDirectory(prefix='audit-render-') as tmp:
        temp = Path(tmp)
        md = '# 自查报告\n\n' + '\n'.join('## ' + title + '\n\n' + '\n\n'.join(lines) + '\n' for title, lines in sections)
        (temp/'audit.md').write_text(md, encoding='utf-8')
        (temp/'audit.html').write_text(_html_document(sections), encoding='utf-8')
        docx_source = temp / 'audit.docx'
        def ensure_docx():
            if not docx_source.exists():
                _docx(docx_source, sections)
            return docx_source
        for fmt in dict.fromkeys(formats):
            if fmt not in REPORT_NAMES:
                missing.append({'format':fmt,'reason':'unsupported format'}); continue
            target = out / REPORT_NAMES[fmt]
            try:
                origin = None
                if fmt in ('md','html'): shutil.copyfile(temp/REPORT_NAMES[fmt], target)
                elif fmt == 'docx': shutil.copyfile(ensure_docx(), target)
                elif fmt == 'word_pdf':
                    source = ensure_docx()
                    retained_source = out / (REPORT_NAMES['docx'] if 'docx' in formats else RETAINED_SOURCE_NAMES[fmt][1])
                    shutil.copyfile(source, retained_source)
                    origin = _word_pdf(retained_source, target)
                else:
                    retained_source = out / (REPORT_NAMES['html'] if 'html' in formats else RETAINED_SOURCE_NAMES[fmt][1])
                    shutil.copyfile(temp/'audit.html', retained_source)
                    origin = _html_pdf(retained_source, target)
                item = {'path':target.relative_to(root).as_posix(),'format':fmt,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'derived_from':digest}
                if expected_skill_lock_sha256 is not None:
                    item['validation_skill_lock_sha256'] = expected_skill_lock_sha256
                if origin:
                    source_path = temp / ('audit.docx' if fmt == 'word_pdf' else 'audit.html')
                    item.update(tool=origin[0], source_format=origin[1], source_sha256=hashlib.sha256(source_path.read_bytes()).hexdigest())
                    item['source_path'] = retained_source.relative_to(root).as_posix()
                generated.append(item)
            except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
                if target.exists(): target.unlink()
                missing.append({'format':fmt,'reason':str(exc)})
    return {'generated':generated,'missing':missing}

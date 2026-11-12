"""Validate claim-to-paper handoff; signatures do not certify mathematical truth."""
import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from .research_protocol import binds_files, protocol_digest, validated_analytic_proofs
else:
    from research_protocol import binds_files, protocol_digest, validated_analytic_proofs


def digest(data):
    return hashlib.sha256(json.dumps({k:v for k,v in data.items() if k!='review'},
        sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def check(root, data, ledger, paper=None, studies=None, *, analytic_context=None):
    errors=[]
    def require(ok, msg):
        if not ok: errors.append(msg)
    def text(x): return isinstance(x,str) and bool(x.strip())
    def normalize(value): return ''.join(value.split())
    def file(name):
        p=(Path(root)/name).resolve()
        if not p.is_relative_to(Path(root).resolve()): raise ValueError('path escape')
        return p
    try:
        require(data['schema_version']==1,'unsupported handoff schema')
        proofs = validated_analytic_proofs(root, ledger, studies, analytic_context)
        critical={x['claim_id'] for x in ledger['claims'] if x.get('critical') is True}
        units=data['units']; ids=[x['claim_id'] for x in units]
        require(bool(critical) and critical<=set(ids),'missing critical claim handoff')
        require(len(ids)==len(set(ids)),'duplicate claim handoff')
        require(set(ids)<={x['claim_id'] for x in ledger['claims']},'unknown claim')
        authors=set()
        for unit in units:
            label=unit['claim_id']; authors.add(unit['author'])
            for field in ('author','question','derivation','method_choice','finding','strongest_objection',
                          'test_performed','test_result','scope','paper_section','paper_excerpt'):
                require(text(unit.get(field)),f'{label}: missing {field}')
            require(unit.get('disposition') in ('resolved','bounded'),f'{label}: unresolved objection')
            comparison_id = unit.get('comparison_id')
            proof = proofs.get(label)
            proof_reference = unit.get('analytic_proof_sha256')
            if proof is not None:
                require(comparison_id is None and unit.get('intervention_definition') is None,
                        f'{label}: analytic proof cannot claim a comparison')
                require(proof_reference == protocol_digest(proof), f'{label}: analytic proof reference mismatch')
                require(unit.get('finding') == proof['restricted_conclusion'],
                        f'{label}: finding differs from reviewed restricted conclusion')
                require(normalize(proof['restricted_conclusion']) in normalize(unit['paper_excerpt']),
                        f'{label}: paper excerpt omits reviewed restricted conclusion')
            elif comparison_id is not None or studies is not None:
                matched = [s for s in (studies or []) if s.get('study_id') == comparison_id and label in s.get('claim_ids', [])]
                require(len(matched) == 1, f'{label}: comparison reference missing or ambiguous')
                if len(matched) == 1:
                    require(text(unit.get('intervention_definition')) and unit['intervention_definition'] == matched[0].get('intervention', {}).get('definition'), f'{label}: intervention definition mismatch')
            if proof is None:
                require(proof_reference is None, f'{label}: analytic proof reference requires validated analytical context')
            anchors=unit['anchors']
            require(isinstance(anchors,list) and bool(anchors),f'{label}: evidence required')
            kinds=set()
            for a in anchors:
                kinds.add(a['kind']); raw=file(a['path']).read_bytes()
                require(hashlib.sha256(raw).hexdigest()==a['sha256'],f'{label}: stale evidence')
                require(text(a['excerpt']) and a['excerpt'] in raw.decode('utf-8-sig'),f'{label}: excerpt absent')
                require(text(a.get('supports')),f'{label}: explain evidence support')
            require({'derivation','validation'}<=kinds,f'{label}: derivation and validation anchors required')
            if proof is not None:
                for kind, field in (('derivation', 'proof_evidence'), ('validation', 'boundary_evidence')):
                    require(binds_files((anchor for anchor in anchors if anchor['kind'] == kind), proof[field]),
                            f'{label}: {kind} anchors do not bind reviewed analytic evidence')
        review=data['review']
        require(text(review.get('reviewer')) and review['reviewer'] not in authors,'author cannot be sole reviewer')
        require(review.get('reviewer_kind') in ('agent','human'),'invalid reviewer kind')
        require(review.get('status')=='accepted' and review.get('content_sha256')==digest(data),'stale/pending research review')
        require(review.get('ledger_sha256')==hashlib.sha256(json.dumps(ledger,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),'stale ledger binding')
        reviews=review['units']; require(set(reviews)==set(ids),'review must cover each unit')
        for key in ids:
            require(text(reviews.get(key)),f'{key}: missing substantive review')
        if paper is not None:
            import fitz
            p=file(paper)
            with fitz.open(p) as doc:
                for unit in units:
                    page=unit.get('paper_page')
                    if type(page) is not int or not 1<=page<=len(doc):
                        errors.append(f'{unit["claim_id"]}: invalid final page'); continue
                    require(normalize(unit['paper_excerpt']) in normalize(doc[page-1].get_text()),
                            f'{unit["claim_id"]}: argument missing from final PDF')
            require(review.get('paper_sha256')==hashlib.sha256(p.read_bytes()).hexdigest(),'stale final PDF review')
    except (KeyError,TypeError,ValueError,OSError,AttributeError,ImportError,RuntimeError) as exc:
        errors.append(f'invalid handoff: {exc}')
    return {'passed':not errors,'errors':errors,'semantic_truth_certified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True); p.add_argument('--handoff',required=True)
    p.add_argument('--ledger',required=True); p.add_argument('--paper')
    a=p.parse_args()
    def load(name):
        path=(a.root/name).resolve()
        if not path.is_relative_to(a.root.resolve()): raise ValueError('path escape')
        return json.loads(path.read_text(encoding='utf-8-sig'))
    result=check(a.root,load(a.handoff),load(a.ledger),a.paper)
    print(json.dumps(result,ensure_ascii=False,indent=2)); raise SystemExit(not result['passed'])

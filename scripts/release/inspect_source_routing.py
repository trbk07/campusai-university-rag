"""Offline source-routing comparison; never constructs or calls an LLM client.

Captures the service's effective evidence at the generator boundary, not answer
predictions. This diagnostic is not a new benchmark accuracy/Recall@k score.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from dataclasses import asdict
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

from .trace_three_school_run import runtime_hashes, save, sha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-bank',type=Path,required=True)
    parser.add_argument('--index',type=Path,required=True)
    parser.add_argument('--cases',nargs='+',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=Path.cwd().resolve();output=args.output.resolve()
    if not output.is_relative_to(root):raise ValueError('output_outside_workspace')
    bank=json.loads(args.public_bank.read_text(encoding='utf-8'))
    cases=[c for c in bank['cases'] if c['id'] in args.cases]
    if len(cases)!=len(set(args.cases)):raise ValueError('unknown_case')
    if any(len(c['turns'])!=1 for c in cases):raise ValueError('single_turn_diagnostic_only')
    index=args.index.resolve()
    index_hashes={str(p.relative_to(index)):sha(p) for p in index.rglob('*') if p.is_file()}
    output.mkdir(parents=True,exist_ok=False)
    from ..operations.local import configure_local
    from ..operations.local_state import configure_cpu_budget
    from ..operations.encoder_assets import verify_encoder
    from campusai.retrieval.model_runtime import retrieval_runtime
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.rag.grounding import GroundedAnswer,GroundedAnswerGenerator
    from campusai.rag.service import CampusAIQueryService
    configure_local();configure_cpu_budget(os.environ)
    revision=os.environ['CAMPUSAI_DENSE_REVISION']
    snapshot=verify_encoder(os.environ)
    retrieval_runtime().register_encoder_snapshot(os.environ['CAMPUSAI_DENSE_MODEL'],revision,
        snapshot,os.environ['CAMPUSAI_DENSE_MANIFEST_SHA256'],allowed_devices=('cpu','cuda','cuda:0'))
    class CaptureEvidence(GroundedAnswerGenerator):
        def __init__(self):
            super().__init__(None,max_context_chars=8000,balanced_context=True,source_citations=True,
                             compact_citation_ids=True,repair_invalid_answers=True)
            self.evidence=None
        def answer(self,question,results,language='vi',**kwargs):
            self.evidence=[dict(effective_rank=i,**asdict(result)) for i,result in enumerate(results,1)]
            return GroundedAnswer('Offline diagnostic: generation disabled.',(), 'low',True,
                                  reason='no_retrieval_evidence',evidence_status='missing')
    retriever=HybridRetriever(index,dense_device=os.environ.get('CAMPUSAI_DENSE_DEVICE','cpu'),
        dense_model_name=os.environ['CAMPUSAI_DENSE_MODEL'],dense_model_revision=revision)
    generator=CaptureEvidence()
    service=CampusAIQueryService(retriever,generator,default_mode='auto',context_candidates=8,
                                confirm_institution_scope=True)
    frozen=runtime_hashes(root)
    save(output/'manifest.json',dict(kind='offline_routing_diagnostic',provider_calls=0,
        generation_disabled=True,not_accuracy_measurement=True,source_scope=bank['doc_ids'],
        public_bank_sha256=sha(args.public_bank),runtime_files_sha256=frozen,index_files_sha256=index_hashes,
        alias_resolution='deterministic_only; no provider available',cases=args.cases))
    records=[]
    try:
        for case in cases:
            record=dict(case_id=case['id'],question=case['turns'][0],variants={})
            for variant in ['clarification_only','source_options']:
                generator.evidence=None
                started=time.perf_counter()
                with patch('campusai.rag.source_options.can_offer',return_value=False) if variant=='clarification_only' else nullcontext():
                    answer=service.ask(case['turns'][0],doc_ids=bank['doc_ids'],mode='auto')
                record['variants'][variant]=dict(seconds=time.perf_counter()-started,
                    generator_boundary_reached=generator.evidence is not None,
                    effective_evidence=generator.evidence,
                    routing=asdict(retriever.last_trace) if retriever.last_trace else None,
                    context_resolution=getattr(service._request_local,'context_trace',None),
                    reason=answer.reason)
                print(case['id'],variant,'evidence',len(generator.evidence or []),flush=True)
            records.append(record)
        save(output/'routing.json',records)
        if runtime_hashes(root)!=frozen:raise ValueError('candidate_changed')
        if {str(p.relative_to(index)):sha(p) for p in index.rglob('*') if p.is_file()}!=index_hashes:
            raise ValueError('index_changed')
        save(output/'integrity.json',dict(runtime_unchanged=True,index_unchanged=True,
            provider_calls=0,answer_predictions_collected=0,cases=len(records)))
    finally:service.close()


if __name__=='__main__':main()

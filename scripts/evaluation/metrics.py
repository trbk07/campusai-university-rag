from collections import Counter
import math


def proportion(correct,total,unknown=0):
    return dict(correct=correct,total=total,unknown=unknown,
        status='VERIFIED' if total and not unknown else 'NOT_VERIFIED',
        percent=100*correct/total if total and not unknown else None)


def rank_scores(ranked,qrels,limit=5):
    if any(identity not in qrels for identity in ranked[:limit]):
        raise ValueError('unjudged_retrieved_chunk')
    if any(type(value) is not int or not 0<=value<=2 for value in qrels.values()):
        raise ValueError('invalid_graded_relevance')
    seen=set();gains=[];first=None
    for rank,identity in enumerate(ranked[:limit],1):
        grade=qrels[identity] if identity not in seen else 0
        seen.add(identity)
        if grade and first is None:first=rank
        gains.append((2**grade-1)/math.log2(rank+1))
    ideal=sum((2**grade-1)/math.log2(rank+1)
        for rank,grade in enumerate(sorted(qrels.values(),reverse=True)[:limit],1))
    return dict(reciprocal_rank_at_k=1/first if first else 0.,
        ndcg_at_k=sum(gains)/ideal if ideal else None)


def complete_recall(required_units,ranked_support,limit):
    if not required_units:raise ValueError('answerable_evidence_units_required')
    seen=set().union(*(set(row['units']) for row in ranked_support[:limit]))
    return set(required_units)<=seen


def summarize(rows):
    if not rows or len({row['id'] for row in rows})!=len(rows):raise ValueError('missing_or_duplicate_score_rows')
    for row in rows:
        if any(type(row[field]) is not bool for field in ('answerable','retrieval_verified')):
            raise ValueError('scoring_flags_must_be_boolean')
        for field in ('refused_or_unusable','hallucination','critical_hallucination','cited_answer_complete'):
            if row.get(field) is not None and type(row[field]) is not bool:
                raise ValueError('review_judgment_must_be_boolean_or_unknown')
    def answers(subset):
        values=[r['answer_correct'] for r in subset]
        if any(value is not None and type(value) is not bool for value in values):raise ValueError('answer_grade_must_be_boolean_or_unknown')
        return proportion(sum(value is True for value in values),len(values),sum(value is None for value in values))
    answerable=[r for r in rows if r['answerable']]
    retrieval={};known=[r for r in answerable if r['retrieval_verified']]
    for limit in (1,3,5):
        retrieval[str(limit)]=proportion(sum(complete_recall(r['required_units'],r['ranked_support'],limit) for r in known),
            len(answerable),len(answerable)-len(known))
    recalled=[r for r in known if complete_recall(r['required_units'],r['ranked_support'],5)]
    conditional=answers(recalled) if recalled else proportion(0,0)
    if len(known)!=len(answerable):
        conditional=dict(status='NOT_VERIFIED',percent=None,
            eligibility_unknown=len(answerable)-len(known),known_eligible_subset=conditional)
    citation_values=[c['correct'] for r in rows for c in r['citations']]
    if any(v is not None and type(v) is not bool for v in citation_values):raise ValueError('citation_grade_must_be_boolean_or_unknown')
    citations=proportion(sum(v is True for v in citation_values),len(citation_values),sum(v is None for v in citation_values))
    rejection=proportion(sum(r['refused_or_unusable'] is True for r in answerable),len(answerable),
        sum(r['refused_or_unusable'] is None for r in answerable))
    citation_coverage=proportion(sum(r.get('cited_answer_complete') is True for r in answerable),len(answerable),
        sum(r.get('cited_answer_complete') is None for r in answerable))
    latencies=[r['latency_seconds'] for r in rows if r['latency_seconds'] is not None]
    if any(not math.isfinite(value) or value<0 for value in latencies):raise ValueError('invalid_observed_latency')
    latencies.sort()
    latency=dict(observed=len(latencies),missing=len(rows)-len(latencies),
        p50_seconds=latencies[math.ceil(len(latencies)*.5)-1] if latencies else None,
        p95_seconds=latencies[math.ceil(len(latencies)*.95)-1] if latencies else None,
        method='nearest_rank_all_observed_attempts',status='VERIFIED' if len(latencies)==len(rows) else 'NOT_VERIFIED')
    groups={name:answers([r for r in rows if r['group']==name]) for name in sorted({r['group'] for r in rows})}
    sessions={}
    counts=Counter(r['conversation_id'] for r in rows)
    for identity,count in counts.items():
        if count>1:
            values=[r['answer_correct'] for r in rows if r['conversation_id']==identity]
            sessions[identity]=None if any(v is None for v in values) else all(values)
    multi=proportion(sum(v is True for v in sessions.values()),len(sessions),sum(v is None for v in sessions.values()))
    hallucinations={field:dict(count=sum(r.get(field) is True for r in rows),
        unknown=sum(r.get(field) is None for r in rows),status='VERIFIED' if all(r.get(field) is not None for r in rows) else 'NOT_VERIFIED')
        for field in ('hallucination','critical_hallucination')}
    return dict(turns=len(rows),answer_accuracy=answers(rows),recall_at_k=retrieval,
        conditional_generation_accuracy=conditional,conditional_retrieval_unknown=len(answerable)-len(known),
        semantic_citation_precision=citations,complete_cited_answer_coverage=citation_coverage,
        false_rejection_rate=rejection,latency=latency,
        group_accuracy=groups,whole_multiturn_accuracy=multi,multiturn_sessions=sessions,**hallucinations)

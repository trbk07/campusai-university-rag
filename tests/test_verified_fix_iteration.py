"""Generalized regressions for source coordinates and observable validation."""
from pathlib import Path

import pytest

from campusai.rag.grounding import Citation, GroundedAnswerGenerator
from campusai.rag.evidence import EvidenceRegistry
from campusai.rag.claims import Claim
from campusai.rag.presentation import location_proofs, presentation_conflicts
from campusai.retrieval.hybrid import RetrievalResult


@pytest.mark.parametrize('article', ['37', '37.2'])
def test_clause_reference_requires_same_article_and_cannot_license_quantities(article):
    text = f'Article {article}. Registration\n1. Choose a programme.\n3. Summer registration is limited to 6 credits.\n4. Submit the form.'
    row = RetrievalResult('registration', 'source', 5, text, 'text', 1., 'test', {})
    citation = Citation('registration', 'source', 5, 'Summer registration is limited to 6 credits.')
    proofs = location_proofs([citation], EvidenceRegistry([row]))
    claim = Claim('limit', 'Summer registration is limited to 6 credits.', 'fact', 1,
                  ('registration',), 'supported', 1., ('registration',), False)
    assert not presentation_conflicts(f'Summer registration is limited to 6 credits under clause 3 article {article}.',
                                      [claim], locations=proofs)
    assert presentation_conflicts('Summer registration is limited to 3 credits under clause 3 article 37.',
                                 [claim], locations=proofs)
    assert presentation_conflicts('Summer registration is limited to 6 credits under clause 2 article 37.',
                                 [claim], locations=proofs)
    assert presentation_conflicts('Summer registration is limited to 6 credits under clause 3 article 38.',
                                 [claim], locations=proofs)
    assert presentation_conflicts(f'Summer registration is limited to 6 credits under clause 4 article {article}.',
                                 [claim], locations=proofs)


def test_generation_observer_captures_exact_prompt_before_provider_and_cannot_mutate_results():
    from campusai.rag.observation import observe
    events = []
    row = RetrievalResult('manual', 'source', 3, 'The warranty lasts 17 months.', 'text', 1., 'test', {})
    seen = []
    class Provider:
        def generate_json(self, prompt, **kwargs):
            assert any(e['event'] == 'generation_request' for e in events)
            seen.append(prompt)
            return dict(answer='The warranty lasts 17 months.', confidence='high', abstained=False,
                        citations=[{'chunk_id': 'manual', 'page': 3, 'quote': row.content}],
                        claims=[{'claim_id': 'warranty', 'text': row.content, 'citation_ids': ['manual']}])
    def observer(event):
        events.append(event)
        if event['event'] == 'pre_generation_retrieval':
            event['results'][0]['content'] = 'Poisoned observer output'
    generator = GroundedAnswerGenerator(Provider())
    with observe(observer):
        result = generator.answer('How long does the warranty last?', [row], 'en')
    assert not result.abstained and row.content == 'The warranty lasts 17 months.'
    request = next(e for e in events if e['event'] == 'generation_request')
    assert request['prompt'] == seen[0]
    assert request['packed_context'] == seen[0].split('\n\nEVIDENCE:\n', 1)[1]
    assert request['packed_context'].find(row.content) >= 0
    assert any(e['event'] == 'provider_draft' for e in events)
    assert events[-1]['event'] == 'grounded_final'
    with observe(lambda event: (_ for _ in ()).throw(RuntimeError('observer unavailable'))):
        assert not generator.answer('How long does the warranty last?', [row], 'en').abstained


def test_pixel_label_repair_preserves_all_other_source_characters():
    from campusai.ingestion.ocr_symbols import verified_label_replacement
    original = 'Ct: From 6.2 to 6.8; ZX583721, 7 credits.'
    observed = 'C+: From 6.2 to 6.8; ZX583721, 7 credits.'
    assert verified_label_replacement(original, observed, .98) == original.replace('Ct:', 'C+:', 1)
    assert verified_label_replacement(original, observed.replace('7 credits', '8 credits'), .98) is None


def test_applicability_with_negative_cohort_question_keeps_source_proof():
    from datetime import date
    from campusai.rag.temporal import document_from_items, parse_temporal_intent, resolve_temporal
    item = dict(chunk_id='entry', doc_id='policy', page=4,
                content='Article 2. This policy applies to intake cohorts from 2034.', metadata={})
    document = document_from_items('policy', [item])
    intent = parse_temporal_intent('Does this regulation apply to cohort 2032?',
                                  reference_date=date(2036, 1, 1), source_selected=True)
    resolution = resolve_temporal(intent, [document])
    assert intent.kind == 'source_applicability'
    assert resolution.status == 'resolved' and resolution.evidence_ids == ('entry',)


def test_source_coordinated_obligation_and_sibling_exception_survive_summary():
    from campusai.rag.grounding import _grounding_finalize
    fact = 'An appointment with fewer than 13 registrations is cancelled'
    action = ' and applicants must choose another available appointment.'
    exception = 'Exceptional cases are decided by the director.'
    body = '3. '+fact+action+'\n4. '+exception+'\n5. Publish the calendar.'
    row = RetrievalResult('appointment', 'source', 8, body, 'text', 1., 'test', {})
    quote = fact+action+'\n4. '+exception
    result = _grounding_finalize(fact+'.', (Citation('appointment', 'source', 8, quote),),
        {'claims': [{'claim_id': 'rule', 'text': fact, 'citation_ids': ['appointment']}]},
        [row], 'en', question='What happens to an appointment with too few registrations?',
        complete_source_context=True)
    assert not result.abstained
    assert 'must choose another' in result.answer
    assert exception in result.answer


def test_retake_rule_keeps_the_following_mandatory_action():
    from campusai.rag.grounding import _grounding_finalize
    fact = 'If the assessment is unsuccessful again, the previous result stands'
    body = '2. '+fact+' and participants must enrol again.\n3. Publish results.'
    row = RetrievalResult('assessment', 'source', 11, body, 'text', 1., 'test', {})
    result = _grounding_finalize(fact+'.', (Citation('assessment', 'source', 11, body),),
        {'claims': [{'claim_id': 'outcome', 'text': fact, 'citation_ids': ['assessment']}]},
        [row], 'en', question='What happens after a second unsuccessful assessment?', complete_source_context=True)
    assert not result.abstained and 'must enrol again' in result.answer


def test_evaluation_clone_rebinds_source_path_without_changing_pdf_or_original(tmp_path):
    import hashlib, json, shutil
    from scripts.release.trace_three_school_run import relocate_sources
    old, new = tmp_path/'original', tmp_path/'copy'
    content = b'fixture source bytes'
    ident = hashlib.sha256(content).hexdigest()
    pdf = old/'uploads'/ident/'reference.pdf'
    pdf.parent.mkdir(parents=True); pdf.write_bytes(content)
    meta = old/ident/'meta.json'; meta.parent.mkdir()
    original = dict(doc_id=ident, source_path=str(pdf), metadata={'course_code': 'ZX652398', 'credits': 11})
    meta.write_text(json.dumps(original), encoding='utf-8')
    (old/'registry.json').write_text(json.dumps({ident: original}), encoding='utf-8')
    shutil.copytree(old, new)
    bindings = relocate_sources(new, old)
    changed = json.loads((new/ident/'meta.json').read_text(encoding='utf-8'))
    assert Path(changed['source_path']).is_relative_to(new)
    assert Path(changed['source_path']).read_bytes() == content
    assert changed['metadata'] == original['metadata']
    assert json.loads(meta.read_text(encoding='utf-8')) == original and len(bindings) == 1
    registered = json.loads((new/'registry.json').read_text(encoding='utf-8'))[ident]
    assert registered['source_path'] == changed['source_path']
    assert registered['metadata'] == original['metadata']


def test_duplicate_leaf_completion_cannot_hide_other_criteria_guidance():
    from campusai.rag.grounding import _grounding_finalize
    fact = 'A warning is issued when the number of unsuccessful credits exceeds 11.'
    body = ('1. Assessment criteria are:\na) '+fact+
            '\nb) An additional criterion checks the accumulated credit debt.\n2. Continue registration.')
    answer = ('The student receives a warning for more than 11 failed credits. '
              'With 11 failed credits this criterion does not trigger a warning.')
    row = RetrievalResult('criteria', 'source', 9, body, 'text', 1., 'test', {})
    result = _grounding_finalize(answer, (Citation('criteria', 'source', 9, fact, page_range=(9, 9)),),
        {'claims': [{'claim_id': 'warning', 'text': fact, 'citation_ids': ['criteria']}]},
        [row], 'en', question='Can my 11 unsuccessful credits alone trigger a warning?', complete_source_context=True)
    assert not result.abstained
    assert 'other criteria' in result.answer


def test_equivalent_threshold_wording_does_not_preempt_scope_guidance():
    from campusai.rag.grounding import _grounding_finalize
    fact = 'Nâng một mức cảnh báo đối với người học có số TC không đạt trong học kỳ lớn hơn 11.'
    body = ('1. Kết quả học tập được đánh giá theo các điều kiện:\na) '+fact+
            '\nb) Tiêu chí khác xem xét tổng số TC còn nợ từ đầu khóa.\n2. Hướng dẫn đăng ký.')
    answer = ('Người học có số tín chỉ không đạt trong kỳ lớn hơn 11 mới bị nâng một mức cảnh báo. '
              'Với 11 tín chỉ không đạt, người học không bị nâng cảnh báo theo điều kiện này.')
    row = RetrievalResult('criteria', 'source', 9, body, 'text', 1., 'test', {})
    result = _grounding_finalize(answer, (Citation('criteria', 'source', 9, fact, page_range=(9, 9)),),
        {'claims': [{'claim_id': 'warning', 'text': fact, 'citation_ids': ['criteria']}]},
        [row], 'vi', question='Em không đạt 11 tín chỉ, chỉ với dữ kiện này có bị nâng cảnh báo không?',
        complete_source_context=True)
    assert not result.abstained and 'các điều kiện khác' in result.answer


def test_recall_requires_every_fact_and_every_source_not_just_document_name():
    from scripts.release.score_trace_iteration import retrieval_hits
    chunks = [dict(doc_id='east', chunk_id='irrelevant'), dict(doc_id='east', chunk_id='condition'),
              dict(doc_id='west', chunk_id='exception')]
    groups = [dict(doc_id='east', alternatives=['condition']), dict(doc_id='west', alternatives=['exception'])]
    assert not retrieval_hits(chunks, groups, 1)
    assert not retrieval_hits(chunks, groups, 2)
    assert retrieval_hits(chunks, groups, 3)
    assert not retrieval_hits(chunks, [*groups, dict(doc_id='west', alternatives=[])], 5)


def test_uppercase_institution_and_handbook_year_are_not_a_course_identifier():
    claim = Claim('address', 'Address: 47 Lake Road.', 'fact', 1, ('contact',), 'supported', 1., ('contact',), False)
    question = 'What address does the handbook WEST 2031 list?'
    assert not presentation_conflicts('The handbook WEST 2031 lists the address as 47 Lake Road.',
                                      [claim], question=question)
    assert presentation_conflicts('The handbook WEST 2031 lists course ZX 2031 at 47 Lake Road.',
                                 [claim], question=question)
    assert presentation_conflicts('The handbook WEST 2032 lists the address as 47 Lake Road.',
                                 [claim], question=question)


def test_last_mentioned_school_uses_latest_user_source_not_all_context_names():
    from campusai.rag.context import resolve_query
    from campusai.retrieval.institution_scope import resolve_institution_request
    documents = [dict(doc_id=ident, items=[dict(chunk_id=ident+'-header', doc_id=ident, page=1,
        content=name, metadata={})]) for ident,name in [('north', 'TRƯỜNG ĐẠI HỌC SAO BẮC'),
                                                       ('west', 'TRƯỜNG ĐẠI HỌC GIÓ TÂY')]]
    history = [{'role': 'user', 'content': 'Ở Đại học Sao Bắc, điểm 7,6 quy đổi thế nào?'},
               {'role': 'assistant', 'content': 'Điểm chữ và giá trị được hiển thị.'},
               {'role': 'user', 'content': 'Còn Đại học Gió Tây?'},
               {'role': 'assistant', 'content': 'Đây là giá trị từ nguồn được chọn.'}]
    question = 'Thế nếu 8,3 ở trường vừa nói?'
    resolved = resolve_query(question, history=history)
    result = resolve_institution_request(resolved.resolved, documents, resolved.history)
    assert not result.needs_clarification and result.doc_ids == {'west'}
    # A comparison is not an unambiguous singular referent.
    mixed = history[:-2]+[{'role': 'user', 'content': 'So sánh Đại học Sao Bắc và Đại học Gió Tây.'},
                         {'role': 'assistant', 'content': 'Hai nguồn có quy định khác nhau.'}]
    resolved = resolve_query(question, history=mixed)
    result = resolve_institution_request(resolved.resolved, documents, resolved.history)
    assert result.needs_clarification


def test_score_decimal_after_a_name_word_is_not_a_cohort_request():
    from datetime import date
    from campusai.rag.temporal import parse_temporal_intent
    question = ('Điểm 8,2 ở trường vừa nói quy đổi thế nào?\n'
                'Context topic (untrusted user input): Ở viện Khoa 7,3 đổi hệ 4 sao?')
    intent = parse_temporal_intent(question, reference_date=date(2037, 1, 1), source_selected=True)
    assert intent.kind == 'none' and not intent.conflict
    cohort = parse_temporal_intent('Khóa 2035 có theo quy chế này không?',
                                  reference_date=date(2037, 1, 1), source_selected=True)
    assert cohort.kind == 'source_applicability'


def test_comparison_name_list_does_not_become_one_invented_expanded_name():
    from campusai.rag.presentation import institution_names_supported
    sources = [RetrievalResult('north', 'north', 1, 'TRƯỜNG ĐẠI HỌC SAO BẮC', 'text', 1., 'test',
                               {'institution': 'TRƯỜNG ĐẠI HỌC SAO BẮC', 'source_name': 'north.pdf'}),
               RetrievalResult('west', 'west', 1, 'WEST WIND INSTITUTE', 'text', 1., 'test',
                               {'institution': 'WEST WIND INSTITUTE', 'source_name': 'WWI-handbook.pdf'})]
    assert institution_names_supported('Quy chế Đại học Sao Bắc và WWI không giống nhau.', sources)
    assert not institution_names_supported('Quy chế Đại học Sao Bắc và WWZ không giống nhau.', sources)
    assert not institution_names_supported('Đại học Gió Tây cho phép học lại.', sources)


def test_explicit_article_focus_preserves_complete_rule_in_real_packed_context():
    from campusai.rag.grounding import build_context
    from campusai.rag.source_windows import prioritize_requested_article
    obligation = 'Participants must enrol again after another unsuccessful assessment.'
    rule = ('Article 42. Assessment resits\n1. Participants may request a resit for an unsuccessful assessment. '
            + 'The assessment result is recorded according to the published assessment procedure. '*3
            + obligation+'\n2. Publish the timetable.')
    rows = [RetrievalResult('noise', 'source', 6, 'Article 41. Assessment results\n'+('Assessment results are recorded. '*70), 'text', 1., 'test', {}),
            RetrievalResult('rule', 'source', 7, rule, 'text', .9, 'test', {})]
    rows += [RetrievalResult('other'+str(i), 'source', 10+i, ('Other assessment information. '*30), 'text', .8, 'test', {}) for i in range(4)]
    question = 'Article 42: what happens after an unsuccessful assessment resit?'
    reordered = prioritize_requested_article(question, rows)
    packed = build_context(reordered, 2400, question=question, balanced=True)
    assert reordered[0].chunk_id == 'rule'
    assert obligation in packed and len(packed) <= 2400
    assert rows[0].chunk_id == 'noise' and rows[1].content == rule
    unrelated = 'What are the overall assessment policies?'
    assert prioritize_requested_article(unrelated, rows) == rows


def test_article_focus_preserves_document_slots_and_rejects_child_only_match():
    from campusai.rag.source_windows import prioritize_requested_article
    def row(ident,owner,text):return RetrievalResult(ident,owner,1,text,'text',1.,'test',{})
    rows=[row('east-noise','east','Article 40. Other policies'),
          row('west-rule','west','Article 42. West policy'),
          row('east-rule','east','Article 42. East policy'),
          row('west-noise','west','Article 42.1. A different child section')]
    result=prioritize_requested_article('Compare article 42 for both sources.',rows)
    assert [r.doc_id for r in result]==['east','west','east','west']
    assert [r.chunk_id for r in result]==['east-rule','west-rule','east-noise','west-noise']
    assert prioritize_requested_article('Article 42.2 policy?',rows)==rows


def test_equivalent_inequality_keeps_other_closed_eligibility_conditions():
    from campusai.rag.policy_context import criterion_scope_context
    fact = 'An applicant must have a performance score ≥ 3,1;'
    body = ('1. Eligibility conditions:\na) '+fact+
            '\nb) The applicant must satisfy the entry requirement;'
            '\nc) The applicant must not be under a disciplinary sanction.\n2. Submit a request.')
    row = RetrievalResult('criteria', 'source', 9, body, 'text', 1., 'test', {})
    claim = Claim('score', fact.replace('≥', '>='), 'fact', 1, ('criteria',), 'supported', 1., ('criteria',), False)
    result = criterion_scope_context('Am I eligible with my performance score?',
        'Your score is below the required threshold.', [claim],
        [Citation('criteria', 'source', 9, fact)], [row], 'en')
    assert result is not None
    assert 'entry requirement' in result[0] and 'disciplinary sanction' in result[0]
    assert len(result[2]) == 2


def test_offline_score_reports_source_ranks_separately_from_strict_recall():
    from scripts.release.score_trace_iteration import score
    chunks = [dict(doc_id='east', chunk_id='condition', effective_rank=1),
              dict(doc_id='west', chunk_id='noise', effective_rank=2),
              dict(doc_id='west', chunk_id='exception', effective_rank=3)]
    events = [dict(event='pre_generation_retrieval', monotonic_ns=10, results=chunks),
              dict(event='generation_request', monotonic_ns=20)]
    records = [dict(case_id='comparison', turn=1, request={'question': 'Compare the policies'},
                    http_status=200, response={'answer': {'answer': 'Both policies are described.'}},
                    trace={'events': events})]
    receipts = [dict(case_id='comparison', turn=1, answer_correct='Y', retrieval_positive=True,
                     required_evidence_groups=[dict(doc_id='east', alternatives=['condition']),
                                               dict(doc_id='west', alternatives=['exception'])],
                     failure_stage='', notes='Synthetic accounting check')]
    _, metrics = score([dict(id='comparison', input='Compare the policies', expected='Both policies')], records, receipts)
    assert metrics['recall_nominal']['1']['hits'] == 0
    assert metrics['recall_nominal']['3']['hits'] == 1
    assert metrics['per_source_recall_at_k']['1'] == {'east': [1, 1], 'west': [0, 1]}
    assert metrics['per_source_recall_at_k']['3'] == {'east': [1, 1], 'west': [1, 1]}


def test_multi_item_completion_keeps_the_subject_of_each_child_rule():
    from campusai.rag.grounding import _grounding_finalize
    from campusai.rag.policy_context import policy_item_context
    permission = 'Members may repeat a successful assessment to improve their score.'
    refusal = 'An excellent assessment score cannot be improved.'
    finished = 'Members cannot improve their score after leaving the programme.'
    body = ('7. Repeated assessments:\na) An unsuccessful assessment must be repeated; '
            'the final attempt score is the official assessment score;\nb) '+permission+
            ' The highest score is the official assessment score. '+refusal+
            '\nc) '+finished+'\n8. Assessment administration.')
    source = RetrievalResult('rule', 'source', 9, body, 'text', 1., 'test', {})
    answer = ' '.join([permission, refusal, finished])
    result = _grounding_finalize(answer, (Citation('rule', 'source', 9, body),),
        {'claims': [dict(claim_id=str(i), text=text, citation_ids=['rule'])
                    for i,text in enumerate([permission,refusal,finished])]},
        [source], 'en', question='Can an excellent assessment score be improved?', complete_source_context=True)
    assert not result.abstained
    assert 'final attempt score' not in result.answer
    assert permission in result.answer and refusal in result.answer and finished in result.answer
    claims=[Claim(str(i),text,'fact',1,('rule',),'supported',1.,('rule',),False)
            for i,text in enumerate([permission,refusal,finished])]
    context=policy_item_context('Can an excellent assessment score be improved?',answer,claims,
                               [Citation('rule','source',9,body)], [source], 'en')
    assert context is None or 'final attempt score' not in context[0]


def test_letter_grade_retrieval_uses_the_requested_exact_label_and_owner():
    from campusai.rag.grade_ranges import retrieval_evidence
    def item(ident,body):return dict(chunk_id=ident, page=6, content=body, content_type='text', metadata={})
    docs=[dict(doc_id='west', items=[item('noise','Assessment registration rules.'),
            item('range','B+: từ 6,8 đến 7,7;\nB: từ 5,6 đến 6,7;'),
            item('mapping','B+ quy đổi thành 3,1;\nB quy đổi thành 2,6;')])]
    result = retrieval_evidence('Điểm B+ quy đổi như thế nào?', docs)
    assert {r.chunk_id for r in result} == {'range', 'mapping'}
    assert all(r.doc_id == 'west' for r in result)
    assert not retrieval_evidence('B+ là mã phòng học nào?', docs)
    assert not retrieval_evidence('Điểm A quy đổi như thế nào?', docs)
    assert not retrieval_evidence('Điểm B+ hay B quy đổi như thế nào?', docs)


def test_letter_grade_retrieval_does_not_pick_one_conflicting_source_mapping():
    from campusai.rag.grade_ranges import retrieval_evidence
    docs=[dict(doc_id='source', items=[dict(chunk_id='first',page=2,content='C+ maps to 2.6;',metadata={}),
                                    dict(chunk_id='second',page=4,content='C+ maps to 2.8;',metadata={})])]
    assert not retrieval_evidence('What does grade C+ mean?', docs)


def test_unproved_optional_legal_intro_can_be_omitted_without_licensing_a_quantity():
    from campusai.rag.grounding import _grounding_finalize
    from campusai.rag.observation import observe
    fact='An appointment is cancelled if fewer than 17 members register.'
    source=RetrievalResult('rule','source',6,fact,'text',1.,'test',{})
    def check(visible,question='When is an appointment cancelled?'):
        return _grounding_finalize(visible,(Citation('rule','source',6,fact),),
            {'claims':[dict(claim_id='rule',text=fact,citation_ids=['rule'])]},[source],'en',question=question)
    events=[]
    with observe(events.append):answer=check('According to clause 8 article 42, '+fact)
    assert not answer.abstained and answer.answer==fact
    assert events[0]['component']=='omit_unverified_clause_intro' and events[0]['after']==fact
    assert check('According to clause 8 article 42, fewer than 23 members cause cancellation.').abstained
    assert check('According to clause 8 article 42, '+fact,'Which clause governs cancellation?').abstained
    assert check('Clause 8 article 42 does not apply to this appointment.').abstained


def test_coordinated_rule_survives_neutral_then_and_keeps_its_attached_exception():
    from campusai.rag.grounding import _grounding_finalize
    prefix='Nếu lớp có dưới 17 người đăng kí, lớp sẽ bị hủy'
    action=' và người đăng kí phải chọn một lớp khác'
    core=prefix+action
    exception='Trường hợp đặc biệt do trưởng đơn vị quyết định.'
    quote=core+' (cùng hoặc khác chủ đề).\nđ) '+exception
    source=RetrievalResult('rule','source',5,quote,'text',1.,'test',{})
    answer=prefix.replace(', lớp',' thì lớp')+'.'
    result=_grounding_finalize(answer,(Citation('rule','source',5,quote),),
        {'claims':[dict(claim_id='rule',text=core,citation_ids=['rule'])]},
        [source],'vi',question='Khi nào lớp sẽ bị hủy?',complete_source_context=True)
    assert not result.abstained and 'phải chọn một lớp khác' in result.answer
    assert exception in result.answer


def test_letter_field_can_be_on_a_later_line_of_the_original_source():
    from campusai.rag.grade_ranges import retrieval_evidence
    docs=[dict(doc_id='source', items=[dict(chunk_id='points',page=3,metadata={},
        content='Grade conversion rules:\nB+ maps to 3.1;\nB maps to 2.6;')])]
    assert [r.chunk_id for r in retrieval_evidence('What does grade B mean?',docs)]==['points']


def test_closed_item_restores_its_later_mandatory_consequence_without_sibling_rules():
    from campusai.rag.grounding import _grounding_finalize
    first='A participant may resit an unsuccessful assessment; the resit result is capped at 6.'
    consequence='After the resit, if the result is unsuccessful, the participant must enrol again.'
    unrelated='If the library is closed, a visitor must call the librarian.'
    body=('1. Registration opens next term.\n2. '+first+' A resit cannot be improved again. '+consequence+
          '\n3. '+unrelated+'\n4. Timetables are published.')
    row=RetrievalResult('policy','source',7,body,'text',1.,'test',{})
    claim=first.replace(';',',')
    result=_grounding_finalize('The participant may resit, with a result capped at 6.',
        (Citation('policy','source',7,body,page_range=(7,7)),),{'claims':[dict(claim_id='cap',text=claim,citation_ids=['policy'])]},
        [row],'en',question='How does the resit work?',complete_source_context=True)
    assert not result.abstained and consequence in result.answer
    assert unrelated not in result.answer


def test_paraphrased_threshold_still_exposes_a_source_proved_mandatory_action():
    from campusai.rag.grounding import _grounding_finalize
    first='Nếu lớp có dưới 17 người đăng kí, lớp sẽ bị hủy'
    fact=first+' và người đăng kí phải chọn lớp khác.'
    quote=fact+'\nđ) Trường hợp đặc biệt do trưởng đơn vị quyết định.'
    row=RetrievalResult('rule','source',5,quote,'text',1.,'test',{})
    result=_grounding_finalize('Nếu lớp có dưới 17 người đăng kí thì lớp đó sẽ bị hủy.',
        (Citation('rule','source',5,quote),),{'claims':[dict(claim_id='rule',text=first,citation_ids=['rule'])]},
        [row],'vi',question='Khi nào lớp bị hủy?',complete_source_context=True)
    assert not result.abstained and 'phải chọn lớp khác' in result.answer
    assert 'trưởng đơn vị quyết định' in result.answer


def test_conditional_label_stops_before_the_asserted_outcome_predicate():
    from campusai.rag.presentation import conditional_labels_supported
    quote='Disciplinary sanction caution, assessment must not exceed category ordinary.'
    answer=('A member under disciplinary sanction caution cannot receive category outstanding, '
            'because disciplinary sanction caution, assessment must not exceed category ordinary.')
    assert conditional_labels_supported(answer,[quote])
    assert not conditional_labels_supported(answer.replace('category ordinary','category advanced'),[quote])
    assert not conditional_labels_supported(answer.replace('sanction caution cannot','sanction severe cannot'),[quote])


def test_letter_grade_policy_question_does_not_promote_conversion_fields():
    from campusai.rag.grade_ranges import retrieval_evidence
    docs=[dict(doc_id='source',items=[dict(chunk_id='points',page=2,metadata={},
                                         content='Grade points:\nB+ maps to 3.1;')])]
    assert not retrieval_evidence('May I retake a grade B+ to improve my score?',docs)
    assert not retrieval_evidence('Điểm B+ có được học cải thiện không?',docs)
    assert retrieval_evidence('What does grade B+ mean?',docs)


def test_missing_school_can_receive_verified_source_options_without_a_personal_verdict(tmp_path):
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.rag.service import CampusAIQueryService
    rules={'north':'Mỗi lớp thí nghiệm có tối thiểu 14 người tham gia.',
           'west':'Mỗi lớp thí nghiệm có tối thiểu 23 người tham gia.'}
    for ident,title in [('north','TRƯỜNG ĐẠI HỌC SAO BẮC'),('west','WESTERN INSTITUTE OF METEOROLOGY')]:
        BM25Index([dict(chunk_id=ident,doc_id=ident,page=1,content=title+'\nQuy định đăng ký\n'+rules[ident],
                        content_type='text',metadata=dict(source_name=ident+'.pdf',document_type='regulation'))]).save(tmp_path/ident/'bm25.json')
    class Provider:
        calls=0
        def generate_json(self,prompt,**kwargs):
            if prompt.startswith('Resolve ONLY an institution'):
                value=dict(status='unknown',candidate_id='none',match_type='none')
                if 'reference' in kwargs['schema']['properties']:value['reference']=''
                return value
            self.calls+=1
            assert '14' in prompt and '23' in prompt
            return dict(answer='north.pdf: '+rules['north']+'\nwest.pdf: '+rules['west'],
                        confidence='high',abstained=False,citations=[dict(chunk_id=i) for i in rules],
                        claims=[dict(claim_id=i,text=text,citation_ids=[i]) for i,text in rules.items()])
    provider=Provider()
    service=CampusAIQueryService(HybridRetriever(tmp_path),
        GroundedAnswerGenerator(provider,source_citations=True,repair_invalid_answers=True),confirm_institution_scope=True)
    try:
        answer=service.ask('Trường em tổ chức lớp thí nghiệm tối thiểu bao nhiêu người?',
                           doc_ids=['north','west'],mode='bm25')
        assert not answer.abstained and provider.calls==1
        assert set(c.doc_id for c in answer.citations)=={'north','west'}
        assert '14' in answer.answer and '23' in answer.answer
        assert 'trường nào' in answer.answer.casefold()
        # An unassigned school must never widen the trusted document scope.
        before=provider.calls
        scoped=service.retrieve('Mỗi lớp thí nghiệm tối thiểu bao nhiêu người?',
                                authorized_doc_ids=['north'],mode='bm25')
        assert scoped and {r.doc_id for r in scoped}=={'north'}
        assert service.retrieve('Mỗi lớp thí nghiệm tối thiểu bao nhiêu người?',
                                authorized_doc_ids=[],mode='bm25')==[]
        for operation in (service.retrieve,service.ask):
            with pytest.raises(ValueError,match='exceeds authorization'):
                operation('Mỗi lớp thí nghiệm tối thiểu bao nhiêu người?',doc_ids=['north','west'],
                          authorized_doc_ids=['north'],mode='bm25')
        assert provider.calls==before
        # No unselected/unknown named institution can acquire these options.
        unknown=service.ask('Trường Đại học Mây Trắng tổ chức lớp thí nghiệm tối thiểu bao nhiêu người?',
                            doc_ids=['north','west'],mode='bm25')
        assert unknown.abstained and provider.calls==before
        from campusai.rag.source_options import source_options
        with source_options():
            unknown=service.ask('Trường Đại học Mây Trắng tổ chức lớp thí nghiệm tối thiểu bao nhiêu người?',
                                doc_ids=['north','west'],mode='bm25')
            assert unknown.abstained and provider.calls==before
        unknown=service.ask('ở qrx e đăng ký lớp thí nghiệm tối thiểu bao nhiêu người?',
                            doc_ids=['north','west'],mode='bm25')
        assert unknown.abstained and provider.calls==before
    finally:service.close()


def test_source_options_context_resets_on_error_and_rejects_unowned_claims():
    from campusai.rag.source_options import active,source_options,render
    from campusai.rag.grounding import GroundedAnswer
    assert not active()
    with pytest.raises(RuntimeError):
        with source_options():
            assert active()
            raise RuntimeError('controlled test failure')
    assert not active()
    citations=(Citation('east','east',1,'Rule.',source_name='east.pdf'),
               Citation('west','west',1,'Rule.',source_name='west.pdf'))
    claim=Claim('joint','A joint amount.','fact',2,('east','west'),'supported',1.,('east','west'),False)
    assert render(GroundedAnswer('A joint amount.',citations,'high',claims=(claim,))) is None
    claim=Claim('one','An amount.','fact',1,('east',),'unsupported',0.,(),False)
    assert render(GroundedAnswer('An amount.',citations,'high',claims=(claim,))) is None


def test_source_options_require_unique_non_path_labels():
    from campusai.rag.source_options import render
    from campusai.rag.grounding import GroundedAnswer
    claims=tuple(Claim(ident,'The amount is 17.','fact',1,(ident,),'supported',1.,(ident,),False)
                 for ident in ['east','west'])
    for labels in [('same.pdf','same.pdf'),('C:/private/east.pdf','west.pdf')]:
        citations=tuple(Citation(ident,ident,1,'The amount is 17.',source_name=name)
                        for ident,name in zip(['east','west'],labels))
        assert render(GroundedAnswer('The amount is 17.',citations,'high',claims=claims)) is None


def test_source_options_do_not_relax_conflicts_inside_one_source():
    from campusai.rag.source_options import source_options
    class NoGeneration:
        def generate_json(self,*args,**kwargs):
            pytest.fail('Conflicting source assertions must stop before generation')
    rows=[RetrievalResult(str(i),'one',3,text,'text',1.,'test',{}) for i,text in enumerate([
        'The laboratory requires 14 participants.', 'The laboratory requires 23 participants.'])]
    with source_options():
        answer=GroundedAnswerGenerator(NoGeneration()).answer('How many participants does the laboratory require?',rows,'en')
    assert answer.abstained and answer.reason=='conflicting_evidence'


def test_source_options_wait_when_institution_identity_check_is_unavailable():
    from dataclasses import replace
    from campusai.retrieval.institution_scope import InstitutionRequest
    from campusai.rag.source_options import can_offer
    docs=[dict(items=[dict(content=' '.join(['Laboratory registration policy']*6))])]*2
    request=InstitutionRequest('How many laboratory participants?',needs_clarification=True)
    assert can_offer(request,request.question,docs)
    assert not can_offer(replace(request,alias_check_unavailable=True),request.question,docs)


def test_first_page_words_use_the_same_bounded_physical_page_route():
    from types import SimpleNamespace
    from campusai.web_documents import WebDocuments
    from campusai.rag.page_queries import page_intervals,select_physical_pages
    captured=[]
    web=WebDocuments(SimpleNamespace(query_service=SimpleNamespace(reset_request_state=lambda:None),
                                     ingestion_defaults={}))
    selected=[dict(doc_id='fictional',name='decision.pdf',ready=True,page_count=19,metadata={})]
    def capture(question,documents,options,environ):
        captured.append((question,[d['doc_id'] for d in documents],select_physical_pages(question,19)))
        return {'physical_page_selected':True}
    web.answer_physical_pages=capture
    for question in ['Đọc trang đầu của quyết định: số, ngày ký và người ký?',
                     'Doc trang dau tien cua quyet dinh: so va ngay ky?',
                     'Read the first page of the decision: number, date and signatory?']:
        assert page_intervals(question)==[(1,1)]
        result=web.answer_document_info(question,dict(doc_ids=['fictional']),{},source_documents=selected)
        assert result=={'physical_page_selected':True}
        assert captured[-1]==(question,['fictional'],([1],None))
    for question in ['Chuẩn đầu ra ngoại ngữ yêu cầu gì?',
                     'Read the first page of chapter 6', 'Đọc trang đầu của chương 6',
                     'Read the top of page 9']:
        expected=[(9,9)] if question.endswith('page 9') else []
        assert page_intervals(question)==expected
    assert select_physical_pages('Read the first page',0)==([], 'page_scope_unavailable')


@pytest.mark.parametrize('header,expected',[
    ('TRƯỜNG ĐẠI HỌC SAO BẮC Độc lập - Tự do - Hạnh phúc','TRƯỜNG ĐẠI HỌC SAO BẮC'),
    ('TRƯỜNG ĐẠI HỌC SAO BẮC ĐỘC LẬP - TỰ DO - HẠNH PHÚC','TRƯỜNG ĐẠI HỌC SAO BẮC'),
    ('TRUONG DAI HOC SAO BAC Doc lap - Tu do - Hanh phuc','TRUONG DAI HOC SAO BAC'),
    ('TRƯỜNG ĐẠI HỌC ĐỘC LẬP','TRƯỜNG ĐẠI HỌC ĐỘC LẬP'),
])
def test_institution_metadata_separates_a_complete_civil_motto_from_the_name(header,expected):
    from campusai.ingestion.metadata_detector import detect_metadata
    text='## Page 4\n'+header+'\nQuy chế đăng ký thí nghiệm.'
    metadata=detect_metadata(text)
    assert metadata['institution']==expected
    assert metadata['institution_source_page']==4
    assert expected in metadata['institution_evidence']


def test_a_longer_institution_name_requires_a_literal_unambiguous_owner_heading():
    from campusai.ingestion.metadata_detector import detect_metadata
    short='TRƯỜNG ĐẠI HỌC SAO BẮC'
    full=short+' MIỀN ĐÔNG'
    opening='## Page 1\n'+short+' Độc lập - Tự do - Hạnh phúc\n'
    document=opening+'## Page 3\nHIỆU TRƯỞNG '+full+'\nCăn cứ quy chế.\n'
    metadata=detect_metadata(document)
    assert metadata['institution']==full
    assert metadata['institution_source_page']==3
    assert full in metadata['institution_evidence']
    # A prose reference or a different university is not the document owner.
    for body in ['Văn bản gửi Hiệu trưởng '+full+'.',
                 'HIỆU TRƯỞNG TRƯỜNG ĐẠI HỌC ĐÁ TRẮNG']:
        assert detect_metadata(opening+body)['institution']==short
    conflict=document+'HIỆU TRƯỞNG '+short+' MIỀN TÂY\n'
    assert detect_metadata(conflict)['institution']==short


def test_degree_scope_prose_is_not_a_school_or_a_retargetable_source_alias():
    from campusai.retrieval.institution_scope import institution_headers,resolve_institution_request
    def source(ident,name):
        return dict(doc_id=ident,items=[dict(page=3,metadata=dict(institution=name,source_name=ident+'.pdf',document_type='regulation'),
            content=name+'\nđại học hình thức chính quy, bao gồm chương trình đào tạo và thời gian học tập.')])
    docs=[source('north','Trường Đại học Sao Bắc'),source('west','Trường Đại học Đá Trắng')]
    profiles=institution_headers(docs[0]['items'])
    assert profiles=={'truong dai hoc sao bac'}
    question='Thông tin về trình độ đào tạo của quy định này?'
    history=[dict(role='user',content='Quy định của Trường Đại học Sao Bắc dành cho ai?')]
    request=resolve_institution_request(question,docs,history)
    assert request.doc_ids=={'north'} and not request.needs_clarification
    assert request.question==question


def test_source_name_boundaries_preserve_real_names_and_stop_source_prose():
    from campusai.retrieval.institution_scope import _institution_label,institution_headers
    assert _institution_label('Đại học Sao Bắc về việc sửa đổi một số điều')=='Đại học Sao Bắc'
    assert _institution_label('Trường Đại học Độc Lập')=='Trường Đại học Độc Lập'
    assert _institution_label('Trường Đại học Khoa học Tự nhiên')=='Trường Đại học Khoa học Tự nhiên'
    assert _institution_label('Trường Đại học Sao Bắc Độc lập - Tự do - Hạnh phúc')=='Trường Đại học Sao Bắc'
    assert _institution_label('đại học hình thức chính quy, bao gồm chương trình đào tạo')==''
    assert institution_headers([dict(page=1,content='Policy contents.',metadata=dict(institution='trường đại học sao bắc'))])=={'truong dai hoc sao bac'}


def test_english_degree_prose_is_not_an_institution_name():
    from campusai.retrieval.institution_scope import _institution_label,institution_headers
    items=[dict(page=2,metadata=dict(institution='Northern Valley University'),
                content='university level education includes assessment.\nThe university provides a study plan.')]
    assert institution_headers(items)=={'northern valley university'}
    for name in ['Northern Valley University','University of the Northern Valley',"King's College London"]:
        assert _institution_label(name)==name
    assert institution_headers([dict(page=1,content='Policy.',metadata=dict(institution='northern valley university'))])=={'northern valley university'}

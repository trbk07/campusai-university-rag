"""Packing retains source conditions instead of repeated generic discussion."""
import pytest
from campusai.rag.source_windows import verbatim_window
from campusai.rag.grounding import build_context
from campusai.retrieval.hybrid import RetrievalResult


@pytest.mark.parametrize('newline', ['\n','\r\n','\r'])
def test_literal_threshold_condition_survives_wrapped_prose(newline):
    target='2. A project score from 8.7 is permitted only if the student has\na related published article.'
    text=('Article 39. Project assessment\n1. Project scores and published articles are evaluated.\n'
          + 'The project assessment process discusses student scores and published articles.\n'*14
          + target + '\n3. General administrative procedures apply.')
    text=text.replace('\n',newline);target=target.replace('\n',newline)
    result=verbatim_window(text,'Is a project score of 8.7 allowed without a published article?',260)
    assert target in result and result in text and len(result)<=260


def test_obligation_item_is_selected_even_when_question_number_differs():
    target=('8. Residents must keep their room keys. If absent from the residence\n'
            'for more than 3 days, report to both the supervisor and residence office.')
    text=('Article 18. Residence rules\n1. Residence rooms are kept orderly.\n'
          +'Residence residents keep the residence clean and orderly.\n'*18+target+'\n9. Pay all fees on time.')
    result=verbatim_window(text,'Absent from the residence for 5 days without reporting: is this allowed?',240)
    assert target in result and result in text and len(result)<=240


def test_ordinary_number_does_not_prioritize_an_unrelated_conditional_item():
    target='2. Project scores are the weighted average of assessed components.'
    text=('1. The library awards 8.7 points only if an overdue charge is paid.\n'
          +'General academic procedures.\n'*14+target+'\n'+'Unrelated library procedures.\n'*10)
    result=verbatim_window(text,'How are project scores calculated for a score of 8.7?',180)
    assert target in result


def test_explicit_article_remains_stronger_than_other_articles_numeric_condition():
    text=('Article 12. Project assessment\n'+'Project assessment uses component evaluation.\n'*14
          +'Article 13. Publication\nA project score from 8.7 is allowed only if an article is published.')
    result=verbatim_window(text,'Under article 12, is a project score of 8.7 allowed without an article?',240)
    assert 'only if' not in result and result in text


def test_explicit_source_anchor_remains_stronger_than_condition_focus():
    anchor='The project examination includes an oral presentation.'
    text=anchor+'\n'+'Project examination information.\n'*14+'A project score of 8.7 is allowed only if a report is published.'
    result=verbatim_window(text,'Can a project score be 8.7 without a published report?',150,anchors=(anchor,))
    assert anchor in result and result in text


def test_condition_choice_preserves_equally_relevant_conflicting_items():
    one='2. A project score from 8.7 is allowed only if a paper is published.'
    two='3. A project score from 8.7 is allowed only if two papers are published.'
    text='1. Project assessment information.\n'+'Project scores and publications are discussed.\n'*15+one+'\n'+two
    result=verbatim_window(text,'Is a project score of 8.7 allowed without published papers?',220)
    assert one in result and two in result and result in text


def test_balanced_packing_preserves_other_owner_and_table_budget():
    target='2. A project score from 8.7 is permitted only if an article is published.'
    body='1. Project assessment.\n'+'Project scores and articles are discussed.\n'*40+target
    rows=[RetrievalResult('rule','north',7,body,'text',1.,'test',{}),
          RetrievalResult('other','south',4,'General other university rules.\n'*40,'text',1.,'test',{}),
          RetrievalResult('table','south',6,'{"headers":["Item","Number"],"rows":[["Capacity","147"]]}','table',1.,'test',{})]
    ctx=build_context(rows,2000,question='Is a project score of 8.7 allowed without an article?',balanced=True)
    assert target in ctx and rows[2].content in ctx and 'doc_id=south' in ctx and len(ctx)<=2000



def test_vietnamese_threshold_with_diacritics_and_repeated_topic_terms():
    target='2. Hội đồng cho điểm bảo vệ luận văn từ 8,7 trở lên chỉ khi học\nviên có công bố khoa học liên quan đến nội dung luận văn.'
    text=('Điều 18. Điểm luận văn\n'
        '1. Điểm luận văn thạc sĩ là điểm bảo vệ luận văn cộng điểm thưởng công bố khoa học của học viên (nếu có).\n'
        'a) Điểm bảo vệ luận văn là trung bình cộng điểm của các thành viên hội đồng đánh giá luận văn.\n'
        'b) Điểm thưởng công bố khoa học đối với học viên có bài báo khoa học liên quan đến nội dung luận văn.\n'
        + 'Quy trình đánh giá điểm bảo vệ, điểm thưởng công bố khoa học được tổ chức theo kế hoạch.\n'*4
        + target)
    q='Học viên thạc sĩ bảo vệ luận văn đạt 8,8 mà không có công bố khoa học, có hợp điều kiện cho 8,7 trở lên không?'
    result=verbatim_window(text,q,420)
    assert target in result and result in text


def test_vietnamese_absence_obligation_with_colloquial_question():
    target=('8. Không được cho thuê lại hợp đồng ở nội trú đã ký với Nhà trường;\n'
            'phải đăng ký tạm trú; Nếu vắng mặt tại KTX quá 03 ngày phải báo\n'
            'với Trưởng phòng ở và Ban quản lý KTX.')
    text=('Điều 7. Nội quy sinh hoạt\n1. Sinh viên KTX thực hiện nghiêm túc nội quy của KTX.\n'
          +'Không uống rượu, gây mất trật tự. KTX có các hoạt động sinh viên và công tác quản lý.\n'*14
          +target+'\n9. Nộp tiền lệ phí đúng hạn.')
    result=verbatim_window(text,'e vắng ktx tận 5 hôm mà ko báo ai có ổn k?',320)
    assert target in result and result in text


@pytest.mark.parametrize('newline', ['\n','\r\n','\r'])
def test_split_item_numbers_preserve_required_action_and_its_negative_consequence(newline):
    from campusai.rag.conditional_windows import conditional_item_spans
    positive='3.\n\nWhen leave ends, students must submit a return application.'
    negative='6.\n\nIf leave ends without a return application, the absence is unexcused.'
    text=('Article 22. Leave procedures\n'+positive+'\n4.\nOther administrative processes apply.\n'
          +'5.\nClass placement follows the applicable schedule.\n'+negative)
    text=text.replace('\n',newline)
    spans=conditional_item_spans(text,'What happens when leave ends without a return application?')
    quotes=[text[a:b] for a,b in spans]
    assert positive.replace('\n',newline) in quotes
    assert negative.replace('\n',newline) in quotes
    old=negative.replace('\n',newline)
    from campusai.rag.conditional_windows import conditional_window
    # Neither sibling may displace the other when both cannot fit.
    assert conditional_window(text,'What happens when leave ends without a return application?',100,current=old) is None


def test_lettered_condition_cannot_drop_its_governing_parent():
    from campusai.rag.conditional_windows import conditional_window
    parent='1. For part-time research students:'
    child='b) A project score of 8.7 is allowed only if a related paper is published.'
    text=parent+'\na) The registration form is required.\n'+child+'\n2. General provisions.'
    result=conditional_window(text,'Is a project score of 8.7 allowed without a paper?',250)
    assert parent in result and child in result and result in text


def test_conditional_focus_does_not_borrow_an_article_number_as_a_threshold():
    from campusai.rag.conditional_windows import conditional_item_spans
    text=('5. A project report is required only if a waiver is absent.\n'
          '6. A project report is required only if registration has ended.')
    spans=conditional_item_spans(text,'Do I need a project report at 5 credits?')
    assert len(spans)==2


def test_packing_cannot_exceed_a_budget_too_small_for_all_conditions():
    from campusai.rag.conditional_windows import conditional_window
    text=('1. A project score from 8.7 is allowed only if a paper is published.\n'
          +'2. Unrelated administrative procedures.\n'*25
          +'3. A project score from 8.7 is allowed only if two papers are published.')
    assert conditional_window(text,'Is a project score of 8.7 allowed without a paper?',200) is None


def test_conditional_parent_retains_all_children_instead_of_only_colon_heading():
    from campusai.rag.conditional_windows import conditional_item_spans
    text=('1. A research grant is allowed only if the following conditions hold:\n'
          'a) A supervisor signs the application;\n'
          'b) The ethics review is complete.\n2. Other procedures apply.')
    spans=conditional_item_spans(text,'Is a research grant allowed without complete conditions?')
    assert spans and any('ethics review' in text[a:b] and 'supervisor' in text[a:b] for a,b in spans)

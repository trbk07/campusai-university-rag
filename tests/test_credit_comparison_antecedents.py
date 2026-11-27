"""A repeated amount may use one local demonstrative, never another amount."""
import pytest
from test_semester_credit_bounds import ANSWER,finalize

@pytest.mark.parametrize('link',['số lượng này','mức này'])
def test_one_explicit_credit_amount_owns_a_local_demonstrative(link):
    answer=ANSWER.replace('43 tín chỉ là vượt trần',f'43 tín chỉ, {link} vượt quá trần')
    assert not finalize(answer)[0].abstained

@pytest.mark.parametrize('replacement',[
    '44 tín chỉ, số lượng này vượt quá trần',
    '43 tháng, số lượng này vượt quá trần',
    '43 tín chỉ, số lượng này không vượt quá trần',
    '43 tín chỉ, 40 tín chỉ, số lượng này vượt quá trần',
    '43 tín chỉ. Số lượng này vượt quá trần',
    '43 tín chỉ, số lượng khác vượt quá trần',
])
def test_unproved_antecedents_and_wrong_relations_stay_rejected(replacement):
    answer=ANSWER.replace('43 tín chỉ là vượt trần',replacement)
    assert finalize(answer)[0].abstained

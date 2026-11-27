import pytest

from scripts.release.browser_video import page_target


def targets():
    return [dict(id='dialog',type='page',url='edge://sync-confirmation-dialog/'),
        dict(id='application',type='page',url='http://127.0.0.1:1234/#assistant')]


def test_sync_dialog_cannot_replace_explicit_application_target():
    assert page_target(targets(),'application')['id']=='application'


def test_single_local_application_is_selected_over_browser_dialog():
    assert page_target(targets())['id']=='application'


def test_missing_explicit_target_does_not_fall_back_to_unrelated_tab():
    with pytest.raises(StopIteration):page_target(targets(),'closed-application')


def test_multiple_possible_applications_require_explicit_target():
    values=targets()+[dict(id='second',type='page',url='http://127.0.0.1:4567/')]
    with pytest.raises(ValueError,match='ambiguous_video_browser_target'):page_target(values)

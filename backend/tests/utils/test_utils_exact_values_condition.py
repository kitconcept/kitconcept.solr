from kitconcept.solr.services.solr_utils import exact_values_condition
from zExceptions import BadRequest

import pytest


def condition(values):
    return exact_values_condition("Subject", values, "Subject")


class TestUtilsExactValuesCondition:
    @pytest.mark.parametrize("values", [None, "", [], [""], ["", ""]])
    def test_nothing_to_filter_by(self, values):
        assert condition(values) is None

    def test_single_value(self):
        assert condition("Chemie") == 'Subject:("Chemie")'

    def test_single_value_in_a_list(self):
        assert condition(["Chemie"]) == 'Subject:("Chemie")'

    def test_multiple_values_are_ored(self):
        assert condition(["Chemie", "Physik"]) == 'Subject:("Chemie" OR "Physik")'

    def test_empty_values_are_dropped(self):
        assert condition(["", "Physik"]) == 'Subject:("Physik")'

    def test_value_with_space_stays_one_term(self):
        assert condition("Große Übersicht") == 'Subject:("Große Übersicht")'

    def test_quote_is_escaped(self):
        assert condition('say "hi"') == 'Subject:("say \\"hi\\"")'

    def test_backslash_is_escaped(self):
        assert condition("back\\slash") == 'Subject:("back\\\\slash")'
        assert condition("x\\") == 'Subject:("x\\\\")'

    def test_special_characters_are_escaped(self):
        assert condition("a:b") == 'Subject:("a\\:b")'
        assert condition("Chem*") == 'Subject:("Chem\\*")'

    def test_reserved_words_are_kept(self):
        assert condition("R AND D") == 'Subject:("R AND D")'

    def test_fieldname(self):
        assert exact_values_condition("Type", ["News Item"], "portal_type") == (
            'Type:("News Item")'
        )

    def test_tuple(self):
        assert condition(("Chemie", "Physik")) == 'Subject:("Chemie" OR "Physik")'

    @pytest.mark.parametrize("values", [{"a": "Chemie"}, 1, ["Chemie", 1]])
    def test_invalid_values(self, values):
        with pytest.raises(BadRequest) as exc_info:
            exact_values_condition("Type", values, "portal_type")
        assert "'portal_type'" in str(exc_info.value)

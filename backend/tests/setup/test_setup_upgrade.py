from kitconcept.solr import PACKAGE_NAME
from plone.registry.interfaces import IRegistry
from zope.component import getUtility


PROFILE = f"{PACKAGE_NAME}:default"


class TestUpgradeTo1005:
    """The time limit of the Solr queries became a registry record."""

    def test_profile_version(self, profile_last_version):
        assert profile_last_version(PROFILE) == "1005"

    def test_upgrade_adds_the_time_allowed_record(self, portal, setup_tool):
        registry = getUtility(IRegistry)
        key = "kitconcept.solr.time_allowed"
        config = registry["kitconcept.solr.config"]
        # A site as it was before the record was added
        del registry.records[key]
        setup_tool.setLastVersionForProfile(PROFILE, "1004")

        setup_tool.upgradeProfile(PROFILE)

        assert setup_tool.getLastVersionForProfile(PROFILE) == ("1005",)
        assert key in registry.records
        assert registry[key] is None
        assert registry["kitconcept.solr.config"] == config

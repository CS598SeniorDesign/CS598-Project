import pytest


@pytest.fixture(autouse=True)
def _isolate_experiment_tracking(settings):
    """
    Keep tests from writing MLflow or Weights & Biases runs, whatever RECOMMENDER_TRACKERS a local .env sets.
    Tests that need another tracker override the setting themselves.
    """
    settings.RECOMMENDER_TRACKERS = ["log"]


@pytest.fixture(autouse=True)
def _enable_every_feature_flag(settings):
    """
    Run tests with every feature switched on, whatever FEATURE_* variables the environment sets (CI sets none, so every
    flag would otherwise be off). Tests of a disabled feature switch its flag off themselves.
    """
    settings.FEATURE_FLAGS = dict.fromkeys(settings.FEATURE_FLAGS, True)

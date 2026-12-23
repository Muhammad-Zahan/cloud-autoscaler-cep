import pandas as pd
import pytest

from algorithm.cost_model import compare


def test_cost_comparison_uses_provisioned_worker_time(tmp_path):
    reactive = pd.DataFrame({"active_workers": [2, 2], "completed_requests": [50, 50]})
    reactive_workers = pd.DataFrame({"provisioned_workers": [3, 4]})
    predictive = pd.DataFrame({"active_workers": [2, 2], "provisioned_workers": [2, 3],
                               "completed_requests": [50, 50]})
    r = tmp_path / "reactive.csv"
    rw = tmp_path / "reactive-workers.csv"
    p = tmp_path / "predictive.csv"
    reactive.to_csv(r, index=False)
    reactive_workers.to_csv(rw, index=False)
    predictive.to_csv(p, index=False)
    result = compare(r, p, usd_per_worker_hour=1.0, reactive_workers_csv=rw)
    assert result.loc[result.approach == "reactive", "worker_seconds"].iloc[0] == 7
    assert result.loc[result.approach == "predictive", "worker_seconds"].iloc[0] == 5
    assert result.predictive_worker_time_savings_percent.iloc[0] == pytest.approx(200 / 7)

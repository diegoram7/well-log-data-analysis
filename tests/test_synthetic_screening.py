from pathlib import Path

import yaml

from src.well_log_v2 import WellLogV2

ROOT = Path(__file__).resolve().parents[1]


def test_synthetic_las_produces_non_negative_pressure_below_datum():
    config = yaml.safe_load((ROOT / "config" / "config_v2.yaml").read_text(encoding="utf-8"))
    well = WellLogV2(ROOT / "data" / "example" / "synthetic_vertical_well.las", config)
    well.load_data()
    well.preprocess()
    well.run_screening()

    data = well.get_data()
    assert data is not None
    expected = {"GR", "RHOB", "DT", "DTS", "E_DYN_GPA", "UCS_mean", "SV_MPA", "PP_MPA"}
    assert expected <= set(data)
    assert data.loc[data["DEPTH_REF_M"] >= 0, "PP_MPA"].dropna().ge(0).all()
    assert "PFRAC_MPA" not in data
    assert "FRACTURE_PROXY_MPA" in data


def test_report_explicitly_states_educational_scope():
    config = yaml.safe_load((ROOT / "config" / "config_v2.yaml").read_text(encoding="utf-8"))
    well = WellLogV2(ROOT / "data" / "example" / "synthetic_vertical_well.las", config)
    well.load_data()
    well.preprocess()
    well.run_screening()

    report = well.generate_report_text()
    assert "EDUCATIONAL GEOMECHANICS SCREENING REPORT" in report
    assert "not validated for drilling" in report

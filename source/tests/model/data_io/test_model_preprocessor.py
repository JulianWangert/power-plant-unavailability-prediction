from __future__ import annotations


import numpy as np
import pandas as pd
import pytest


from model.data_io import (
    DEFAULT_ANALYTICS_TARGET_COLUMN,
    DEFAULT_TARGET_COLUMN,
    FeaturePreprocessor,
    LOGISTIC_NUMERIC_MISSING_INDICATOR_SOURCE_COLUMNS,
    LogisticFeaturePreprocessor,
    build_features_and_target,
    build_native_features_and_target,
    infer_feature_columns,
    resource_identity_feature_columns,
    select_fitted_feature_preprocessor,
)


def _logistic_preprocessor_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "nominal_power_mw": [100.0, np.nan, 300.0],
            "asset_age_years": [np.nan, 20.0, 30.0],
            "actual_generation_coal_gas": [1.0, 2.0, np.nan],
            "nrv_saldo_mw": [1.0, np.nan, 3.0],
            "state": ["NW", "BY", pd.NA],
            DEFAULT_TARGET_COLUMN: [False, True, False],
        }
    )


def test_logistic_adapter_appends_unscaled_missing_flags_after_base_preprocessor_imputation() -> (
    None
):
    frame = _logistic_preprocessor_frame()
    base = FeaturePreprocessor(
        scale_features=False,
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(frame)
    preprocessor = LogisticFeaturePreprocessor.from_fitted(
        base,
        categorical_missing_indicator_columns=("state",),
    )
    features = preprocessor.transform(frame)
    feature_names = preprocessor.get_feature_names()

    expected_missing = {
        "nominal_power_mw_missing": [0.0, 1.0, 0.0],
        "asset_age_years_missing": [1.0, 0.0, 0.0],
        "actual_generation_coal_gas_missing": [0.0, 0.0, 1.0],
        "nrv_saldo_mw_missing": [0.0, 1.0, 0.0],
        "state__missing": [0.0, 0.0, 1.0],
    }
    for name, expected in expected_missing.items():
        assert features[:, feature_names.index(name)].tolist() == expected

    assert features[1, feature_names.index("nominal_power_mw")] == 200.0
    assert features[0, feature_names.index("asset_age_years")] == 25.0
    assert features[2, feature_names.index("actual_generation_coal_gas")] == 1.5
    assert features[1, feature_names.index("nrv_saldo_mw")] == 2.0


def test_fitted_preprocessor_subset_reuses_fitted_statistics() -> None:
    frame = pd.DataFrame(
        {
            "feature": [1.0, np.nan, 5.0],
            "other": [10.0, 20.0, 30.0],
            "state": ["NW", "BY", "NW"],
            DEFAULT_TARGET_COLUMN: [False, True, False],
        }
    )
    shared = FeaturePreprocessor(
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(frame, feature_columns=("feature", "other", "state"))

    selected = select_fitted_feature_preprocessor(
        shared,
        ("feature", "state"),
    )

    assert selected.feature_columns == ["feature", "state"]
    assert selected.numeric_fill_values == {
        "feature": shared.numeric_fill_values["feature"]
    }


def test_explicit_feature_profile_treats_numeric_strings_as_numeric() -> None:
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2"],
            "lat": ["51.0", "52.5"],
            DEFAULT_TARGET_COLUMN: [False, True],
        }
    )

    preprocessor = FeaturePreprocessor(
        scale_features=False,
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(frame, feature_columns=("resource_eic", "lat"))

    assert preprocessor.numeric_feature_columns == ["lat"]
    assert preprocessor.categorical_feature_columns == ["resource_eic"]
    assert preprocessor.feature_columns == ["lat", "resource_eic"]


def test_fitted_feature_profile_rejects_invalid_numeric_prediction_token() -> None:
    training_frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2"],
            "lat": [51.0, 52.5],
            DEFAULT_TARGET_COLUMN: [False, True],
        }
    )
    preprocessor = FeaturePreprocessor(
        scale_features=False,
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(training_frame, feature_columns=("resource_eic", "lat"))
    prediction_frame = training_frame.assign(
        lat=pd.Series([51.0, "invalid-latitude"], dtype="object")
    )

    with pytest.raises(
        RuntimeError,
        match="Numeric feature 'lat' contains non-numeric or non-finite non-null values",
    ):
        preprocessor.transform(prediction_frame)


@pytest.mark.parametrize("invalid_value", [np.inf, -np.inf])
def test_fitted_feature_profile_rejects_non_finite_numeric_values(
    invalid_value: float,
) -> None:
    training_frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2"],
            "lat": [51.0, 52.5],
            DEFAULT_TARGET_COLUMN: [False, True],
        }
    )
    preprocessor = FeaturePreprocessor(
        scale_features=False,
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(training_frame, feature_columns=("resource_eic", "lat"))
    prediction_frame = training_frame.assign(lat=[51.0, invalid_value])

    with pytest.raises(
        RuntimeError,
        match="Numeric feature 'lat' contains non-numeric or non-finite non-null values",
    ):
        preprocessor.transform(prediction_frame)


def test_logistic_categorical_missing_is_distinct_from_unseen_and_name_collisions() -> (
    None
):
    train_frame = _logistic_preprocessor_frame()
    train_frame["state"] = ["missing", "NW", "BY"]
    base = FeaturePreprocessor(
        scale_features=False,
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(train_frame)
    preprocessor = LogisticFeaturePreprocessor.from_fitted(
        base,
        categorical_missing_indicator_columns=("state",),
    )
    prediction_frame = train_frame.copy()
    prediction_frame["state"] = pd.Series([pd.NA, "HH", "missing"], dtype="string")

    features = preprocessor.transform(prediction_frame)
    feature_names = preprocessor.get_feature_names()

    assert "state__missing" in feature_names
    assert "state__missing_2" in feature_names
    assert features[:, feature_names.index("state__missing_2")].tolist() == [
        1.0,
        0.0,
        0.0,
    ]
    assert features[:, feature_names.index("state__missing")].tolist() == [
        0.0,
        0.0,
        1.0,
    ]
    state_indexes = [
        index
        for index, name in enumerate(base.get_feature_names())
        if name.startswith("state__")
    ]
    assert np.all(features[1, state_indexes] == 0.0)


def test_logistic_adapter_keeps_missing_dummy_for_all_null_training_category() -> None:
    train_frame = _logistic_preprocessor_frame()
    train_frame["daily_weather_code"] = pd.Series(
        [pd.NA] * len(train_frame), dtype="Int64"
    )
    base = FeaturePreprocessor(
        scale_features=False,
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(train_frame)
    assert "daily_weather_code" not in base.categorical_feature_columns
    preprocessor = LogisticFeaturePreprocessor.from_fitted(
        base,
        categorical_missing_indicator_columns=("daily_weather_code",),
    )
    prediction_frame = train_frame.iloc[:2].copy()
    prediction_frame["daily_weather_code"] = pd.Series([pd.NA, 95], dtype="Int64")

    features = preprocessor.transform(prediction_frame)
    feature_names = preprocessor.get_feature_names()

    assert "daily_weather_code__missing" in feature_names
    assert features[:, feature_names.index("daily_weather_code__missing")].tolist() == [
        1.0,
        0.0,
    ]


def test_logistic_adapter_fails_when_a_required_numeric_source_is_absent() -> None:
    frame = _logistic_preprocessor_frame().drop(columns="nrv_saldo_mw")
    base = FeaturePreprocessor(
        scale_features=False,
        target_column=DEFAULT_TARGET_COLUMN,
    ).fit(frame)

    with pytest.raises(RuntimeError, match="absent from the raw feature contract"):
        LogisticFeaturePreprocessor.from_fitted(base)


def test_native_preprocessing_preserves_nulls_without_generated_missing_flags() -> None:
    frame = _logistic_preprocessor_frame()

    features, _, preprocessor = build_native_features_and_target(
        frame,
        fit_preprocessor=True,
        scale_features=False,
    )

    assert set(LOGISTIC_NUMERIC_MISSING_INDICATOR_SOURCE_COLUMNS) <= set(
        features.columns
    )
    assert not {
        f"{column}_missing"
        for column in LOGISTIC_NUMERIC_MISSING_INDICATOR_SOURCE_COLUMNS
    } & set(preprocessor.get_native_feature_names())
    assert pd.isna(features.loc[1, "nominal_power_mw"])
    assert pd.isna(features.loc[2, "actual_generation_coal_gas"])
    assert pd.isna(features.loc[2, "state"])


def test_infer_feature_columns_keeps_allowed_context_and_excludes_metadata() -> None:
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2", "r3"],
            "timestamp": pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC"),
            "lat": [51.0, 52.0, 53.0],
            "lon": [7.0, 8.0, 9.0],
            "nominal_power_mw": [100.0, 200.0, 150.0],
            "is_holiday": [False, True, False],
            "unplanned_outage": [False, False, False],
            "psr_type": ["B01", "B02", "B01"],
            "state": ["NW", "BY", "NW"],
            "nearest_station_number": ["100", "200", "300"],
            "distance_to_station_km": [10.0, 20.0, 30.0],
            "company": ["A", "B", "C"],
            "nearest_station_km": [100.0, 200.0, 300.0],
            "pegel_online_wasserstand_m": [1.0, 2.0, 3.0],
            "pegel_online_wassertemperatur_c": [10.0, 11.0, 12.0],
            "pegel_online_lufttemperatur_c": [20.0, 21.0, 22.0],
            "available_mw": [100.0, 150.0, 125.0],
            "available_mw_percent": [100.0, 75.0, 90.0],
            "available_mw_lag_1h": [100.0, 100.0, 150.0],
            "available_mw_percent_lag_1h": [100.0, 100.0, 75.0],
            "outage_event_active": [False, True, False],
            "outage_nominal_power_mw": [np.nan, 200.0, np.nan],
            "outage_available_power_mw": [np.nan, 150.0, np.nan],
            "outage_capacity_consistent": [np.nan, True, np.nan],
            "outage_history_observed_hours_prev_365d": [8760] * 3,
            "outage_history_365d_complete": [True] * 3,
            "daily_sunrise": [1452237251, 1452237680, 1452237680],
            "daily_sunset": [1452265820, 1452267874, 1452267874],
            "smard_generation_row_count": [4, 8, 12],
            "smard_block_count": [1, 2, 3],
            "smard_generation_quarter_count": [4, 4, 4],
            "actual_generation_gas": [1000.0, 1100.0, 1200.0],
            "actual_generation_gas_lag_1h": [900.0, 1000.0, 1100.0],
            "rebap_preis": [10.0, 20.0, 30.0],
            "rebap_preis_lag_1h": [9.0, 19.0, 29.0],
            "nrv_saldo_mw": [100.0, 200.0, 300.0],
            "nrv_saldo_mw_lag_1h": [90.0, 190.0, 290.0],
            "pegel_wert_lead_168h": [1.0, 2.0, 3.0],
            "hourly_temperature_2m_avg_next_24h": [12.0, 13.0, 14.0],
            "actual_generation_gas_lead_1h": [10.0, 20.0, 30.0],
            DEFAULT_TARGET_COLUMN: [False, True, False],
        }
    )

    feature_columns = infer_feature_columns(frame)

    assert "lat" in feature_columns
    assert "lon" in feature_columns
    assert "is_holiday" in feature_columns
    assert "unplanned_outage" in feature_columns
    assert "state" in feature_columns
    assert "resource_eic" in feature_columns
    assert "nearest_station_number" in feature_columns
    assert "distance_to_station_km" in feature_columns
    assert "nominal_power_mw" in feature_columns
    assert "psr_type" in feature_columns
    assert "company" not in feature_columns
    assert "nearest_station_km" not in feature_columns
    assert "pegel_online_wasserstand_m" not in feature_columns
    assert "pegel_online_wassertemperatur_c" not in feature_columns
    assert "pegel_online_lufttemperatur_c" not in feature_columns
    assert "available_mw" not in feature_columns
    assert "available_mw_percent" not in feature_columns
    assert "available_mw_lag_1h" not in feature_columns
    assert "available_mw_percent_lag_1h" not in feature_columns
    assert "outage_event_active" not in feature_columns
    assert "outage_nominal_power_mw" not in feature_columns
    assert "outage_available_power_mw" not in feature_columns
    assert "outage_capacity_consistent" not in feature_columns
    assert "outage_history_observed_hours_prev_365d" not in feature_columns
    assert "outage_history_365d_complete" not in feature_columns
    assert "daily_sunrise" not in feature_columns
    assert "daily_sunset" not in feature_columns
    assert "smard_generation_row_count" not in feature_columns
    assert "smard_block_count" not in feature_columns
    assert "smard_generation_quarter_count" not in feature_columns
    assert "actual_generation_gas" in feature_columns
    assert "actual_generation_gas_lag_1h" in feature_columns
    assert "rebap_preis" in feature_columns
    assert "rebap_preis_lag_1h" in feature_columns
    assert "nrv_saldo_mw" in feature_columns
    assert "nrv_saldo_mw_lag_1h" in feature_columns
    assert "pegel_wert_lead_168h" in feature_columns
    assert "hourly_temperature_2m_avg_next_24h" in feature_columns
    assert "actual_generation_gas_lead_1h" in feature_columns


def test_build_features_and_target_one_hot_encodes_categoricals() -> None:
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2", "r3"],
            "timestamp": pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC"),
            "lat": [51.0, 52.0, 53.0],
            "lon": [7.0, 8.0, 9.0],
            "nearest_station_number": ["100", "200", "100"],
            "distance_to_station_km": [10.0, 20.0, 30.0],
            "state": ["NW", "BY", "NW"],
            DEFAULT_TARGET_COLUMN: [False, True, False],
        }
    )

    features, target, preprocessor = build_features_and_target(
        frame,
        fit_preprocessor=True,
        scale_features=False,
    )

    feature_names = preprocessor.get_feature_names()
    assert target.tolist() == [0, 1, 0]
    assert features.shape == (3, len(feature_names))
    assert "lat" in feature_names
    assert "lon" in feature_names
    assert "distance_to_station_km" in feature_names
    assert "resource_eic__r1" in feature_names
    assert "resource_eic__r2" in feature_names
    assert "nearest_station_number__100" in feature_names
    assert "nearest_station_number__200" in feature_names
    assert "state__by" in feature_names
    assert "state__nw" in feature_names

    nw_index = feature_names.index("state__nw")
    by_index = feature_names.index("state__by")
    assert features[:, nw_index].tolist() == [1.0, 0.0, 1.0]
    assert features[:, by_index].tolist() == [0.0, 1.0, 0.0]


def test_weather_codes_are_categorical_for_logistic_preprocessing() -> None:
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r1", "r1"],
            "timestamp": pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC"),
            "hourly_weather_code": [0, 61, 0],
            "daily_weather_code": [3, 3, 95],
            "hourly_weather_code_lead_1h": [61, 0, 95],
            DEFAULT_TARGET_COLUMN: [False, True, False],
        }
    )

    _, _, preprocessor = build_features_and_target(
        frame,
        fit_preprocessor=True,
        scale_features=False,
    )

    feature_names = preprocessor.get_feature_names()
    assert "hourly_weather_code" not in feature_names
    assert "daily_weather_code" not in feature_names
    assert "hourly_weather_code_lead_1h" not in feature_names
    assert "hourly_weather_code__0" in feature_names
    assert "hourly_weather_code__61" in feature_names
    assert "daily_weather_code__95" in feature_names
    assert "hourly_weather_code_lead_1h__95" in feature_names


def test_target_columns_are_excluded_but_sql_selected_future_features_can_pass_through() -> (
    None
):
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2"],
            "timestamp": pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC"),
            "nominal_power_mw": [100.0, 200.0],
            "pegel_wert_avg_next_24h": [1.2, 1.5],
            "hourly_temperature_2m_lead_168h": [12.0, 13.0],
            "actual_generation_wind_onshore_avg_next_7d": [1000.0, 1100.0],
            "new_unplanned_outage_start_next_1_2h": [False, True],
            DEFAULT_TARGET_COLUMN: [False, True],
        }
    )

    _, _, preprocessor = build_features_and_target(
        frame,
        fit_preprocessor=True,
        scale_features=False,
    )

    feature_names = preprocessor.get_feature_names()
    assert "pegel_wert_avg_next_24h" in feature_names
    assert "hourly_temperature_2m_lead_168h" in feature_names
    assert "actual_generation_wind_onshore_avg_next_7d" in feature_names
    assert "new_unplanned_outage_start_next_1_2h" not in feature_names


def test_observed_daily_summaries_are_available_for_the_default_target() -> None:
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2"],
            "timestamp": pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC"),
            "daily_temperature_2m_max": [10.0, 11.0],
            "daily_precipitation_sum": [1.0, 2.0],
            "hourly_temperature_2m": [8.0, 9.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True],
            DEFAULT_TARGET_COLUMN: [False, True],
        }
    )

    analytics_features = infer_feature_columns(
        frame, target_column=DEFAULT_ANALYTICS_TARGET_COLUMN
    )
    default_features = infer_feature_columns(frame, target_column=DEFAULT_TARGET_COLUMN)

    assert "daily_temperature_2m_max" in analytics_features
    assert "daily_precipitation_sum" in analytics_features
    assert "hourly_temperature_2m" in analytics_features
    assert "daily_temperature_2m_max" in default_features
    assert "daily_precipitation_sum" in default_features


def test_resource_identity_ablation_keeps_allowed_context() -> None:
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2", "r3"],
            "resource_name": ["Plant A", "Plant B", "Plant C"],
            "gen_unit_eic": ["g1", "g2", "g3"],
            "name_bnetza": ["A", "B", "C"],
            "timestamp": pd.date_range("2024-01-01", periods=3, freq="h", tz="UTC"),
            "lat": [51.0, 52.0, 53.0],
            "lon": [7.0, 8.0, 9.0],
            "nearest_station_number": ["100", "200", "300"],
            "distance_to_station_km": [10.0, 20.0, 30.0],
            "nominal_power_mw": [100.0, 200.0, 150.0],
            "psr_type": ["B01", "B02", "B01"],
            "state": ["NW", "BY", "NW"],
            DEFAULT_TARGET_COLUMN: [False, True, False],
        }
    )

    _, _, preprocessor = build_features_and_target(
        frame,
        fit_preprocessor=True,
        scale_features=False,
        excluded_feature_columns=resource_identity_feature_columns(),
    )

    feature_names = preprocessor.get_feature_names()
    assert not any(feature.startswith("resource_eic__") for feature in feature_names)
    assert not any(feature.startswith("resource_name__") for feature in feature_names)
    assert not any(feature.startswith("gen_unit_eic__") for feature in feature_names)
    assert not any(feature.startswith("name_bnetza__") for feature in feature_names)
    assert "lat" in feature_names
    assert "lon" in feature_names
    assert "distance_to_station_km" in feature_names
    assert "nearest_station_number__100" in feature_names
    assert "nominal_power_mw" in feature_names
    assert "psr_type__b01" in feature_names
    assert "state__nw" in feature_names


def test_unknown_categorical_levels_transform_to_zero_columns() -> None:
    train_frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r2"],
            "timestamp": pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC"),
            "state": ["NW", "BY"],
            DEFAULT_TARGET_COLUMN: [False, True],
        }
    )
    test_frame = pd.DataFrame(
        {
            "resource_eic": ["r3"],
            "timestamp": [pd.Timestamp("2024-01-01T02:00:00Z")],
            "state": ["HH"],
            DEFAULT_TARGET_COLUMN: [False],
        }
    )

    _, _, preprocessor = build_features_and_target(
        train_frame,
        fit_preprocessor=True,
        scale_features=False,
    )
    test_features, _, _ = build_features_and_target(
        test_frame,
        preprocessor=preprocessor,
        for_prediction=True,
        scale_features=False,
    )

    feature_names = preprocessor.get_feature_names()
    state_indexes = [
        index for index, name in enumerate(feature_names) if name.startswith("state__")
    ]

    assert state_indexes
    assert np.all(test_features[0, state_indexes] == 0.0)

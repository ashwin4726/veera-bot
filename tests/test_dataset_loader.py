from scripts.load_dataset import DATASET_SCOPES


def test_dataset_scopes_use_each_payloads_own_id():
    fields = {folder: field for folder, _, field in DATASET_SCOPES}
    payload = {
        "merchant_id": "m1",
        "customer_id": "c1",
        "id": "tr1",
    }
    assert payload[fields["customers"]] == "c1"
    assert payload[fields["triggers"]] == "tr1"

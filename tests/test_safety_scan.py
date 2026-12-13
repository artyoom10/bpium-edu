from scripts.check_secrets import problems


def test_rejects_secret_files_and_model_weights():
    assert problems("weights/model_int8.onnx", b"")
    for path in [".env", ".env.local", ".streamlit/secrets.toml", "weights/model.gguf", "local.db"]:
        assert problems(path, b"")
    assert not problems(".env.example", b"BPIUM_API_TOKEN=\n")


def test_detects_credential_without_printing_value():
    token = b"gh" + b"p_" + b"x" * 36
    assert problems("config.py", token) == ["possible credential"]

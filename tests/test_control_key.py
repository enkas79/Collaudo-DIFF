from smartcollaudo.core.control_key import (
    build_control_key,
    is_numeric_only_description,
    normalize_text,
)


def test_normalize_text_strips_accents_and_punctuation():
    assert normalize_text("Rettilineità, Asse -Y- (0.1/1000 mm)") == "rettilineita asse y 0 1 1000 mm"


def test_build_control_key_defaults_empty_section():
    key = build_control_key(
        section="",
        description="Livellamento basamento inferiore piano XY.",
        instrument="Livella ottica, Riga centesimale",
        requirement="1 mm",
    )
    assert key == (
        "SEM::senza sezione||livellamento basamento inferiore piano xy||livella ottica riga centesimale||1 mm"
    )


def test_is_numeric_only_description():
    assert is_numeric_only_description("5.1") is True
    assert is_numeric_only_description(" 12 ") is True
    assert is_numeric_only_description("5.1 Controllo asse X") is False
    assert is_numeric_only_description("") is False

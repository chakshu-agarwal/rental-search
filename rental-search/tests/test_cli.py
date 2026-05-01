from rental_screener.pipeline.__main__ import build_parser


def test_parser_defaults():
    parser = build_parser()
    args = parser.parse_args([])
    assert args.output == "rental_screener.db"
    assert args.skip == []
    assert args.only is None
    assert args.data_dir == "data"


def test_parser_skip_flags():
    parser = build_parser()
    args = parser.parse_args(["--skip", "bls", "hud"])
    assert set(args.skip) == {"bls", "hud"}


def test_parser_only_flag():
    parser = build_parser()
    args = parser.parse_args(["--only", "zillow"])
    assert args.only == "zillow"


def test_parser_output_flag():
    parser = build_parser()
    args = parser.parse_args(["--output", "/tmp/test.db"])
    assert args.output == "/tmp/test.db"


def test_parser_census_key_flag():
    parser = build_parser()
    args = parser.parse_args(["--census-key", "abc123"])
    assert args.census_key == "abc123"

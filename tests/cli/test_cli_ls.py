import pytest
from click.testing import CliRunner
from earthkit.cli.main import earthkit

from earthkit.cli.data import ls
from earthkit.data.utils.testing import earthkit_examples_file


def test_cli_ls_registered():
    assert earthkit.commands["ls"] is ls


@pytest.mark.parametrize(
    "arguments",
    [
        ["--keys", "parameter.variable,vertical.level"],
        ["--keys", "parameter.variable", "--keys", "vertical.level"],
    ],
)
def test_cli_ls_keys(arguments):
    result = CliRunner().invoke(ls, [earthkit_examples_file("tuv_pl.grib"), "--num", "2", *arguments])
    assert result.exit_code == 0, result.output
    header, *rows = result.output.splitlines()
    assert header.split() == ["parameter.variable", "vertical.level"]
    assert len(rows) == 2


def test_cli_ls_extra_keys():
    result = CliRunner().invoke(ls, [earthkit_examples_file("tuv_pl.grib"), "--extra-keys", "metadata.paramId"])
    assert result.exit_code == 0, result.output
    assert "metadata.paramId" in result.output.splitlines()[0]


def test_cli_ls_usage():
    result = CliRunner().invoke(earthkit, ["ls", "--help"])
    assert result.exit_code == 0
    assert "--keys" in result.output
    for flag in ("-k,", "-n,", "-e,"):
        assert flag not in result.output


def test_cli_ls_stdin():
    with open(earthkit_examples_file("tuv_pl.grib"), "rb") as f:
        data = f.read()
    result = CliRunner().invoke(ls, ["-", "--num", "2", "--keys", "parameter.variable,vertical.level"], input=data)
    assert result.exit_code == 0, result.output
    header, *rows = result.output.splitlines()
    assert header.split() == ["parameter.variable", "vertical.level"]
    assert len(rows) == 2


def test_cli_ls_and_convert_help_describe_source():
    for command in ("ls", "convert"):
        result = CliRunner().invoke(earthkit, [command, "--help"])
        assert result.exit_code == 0
        assert "SOURCE: The earthkit-data source to read" in result.output


def test_cli_ls_num_negative():
    path = earthkit_examples_file("tuv_pl.grib")
    result = CliRunner().invoke(ls, [path, "--num", "-1", "--keys", "parameter.variable,vertical.level"])
    assert result.exit_code == 0, result.output
    header, *rows = result.output.splitlines()
    assert len(rows) == 1

    from earthkit.data import from_source

    last = from_source("file", path).to_fieldlist()[-1]
    assert rows[0].split()[1:] == [last.get("parameter.variable"), str(last.get("vertical.level"))]


def test_cli_ls_cubes():
    result = CliRunner().invoke(
        ls, [earthkit_examples_file("tuv_pl.grib"), "--keys", "parameter.variable,vertical.level", "--cubes"]
    )
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == [
        "parameter.variable  [t, u, v]",
        "vertical.level      [300, 400, 500, 700, 850, 1000]",
    ]


def test_cli_ls_cubes_counts_duplicates():
    # 6 levels for each variable, so each variable is listed 6 times
    result = CliRunner().invoke(ls, [earthkit_examples_file("tuv_pl.grib"), "--keys", "parameter.variable", "--cubes"])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == [
        "                    (6 items)",
        "parameter.variable  [t, u, v]",
    ]


@pytest.mark.parametrize(
    "filename,key",
    [
        ("tuv_pl.nc", "parameter.variable"),
        ("temp_10.bufr", "ident"),
    ],
)
def test_cli_ls_formats(filename, key):
    result = CliRunner().invoke(ls, [earthkit_examples_file(filename), "--num", "2"])
    assert result.exit_code == 0, result.output
    header, *rows = result.output.splitlines()
    assert key in header.split()
    assert len(rows) == 2


def test_cli_ls_missing_source(tmp_path):
    result = CliRunner().invoke(ls, [str(tmp_path / "missing.grib")])
    assert result.exit_code == 2
    assert "does not exist" in result.output

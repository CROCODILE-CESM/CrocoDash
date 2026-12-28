from CrocoDash.forcing.base import *
from CrocoDash.forcing import datm
from CrocoDash.raw_data_access.base import NOLEAP
import pytest
from types import SimpleNamespace
import pandas as pd


@pytest.fixture
def fake_param_case(tmp_path):
    (tmp_path / "user_nl_mom").touch()
    (tmp_path / "user_nl_cice").touch()
    return tmp_path


def test_inspect_user_nl(fake_param_case):
    path = fake_param_case
    (path / "user_nl_mom").write_text("test = 42\n")

    reciever = UserNLConfigParam("test")
    reciever.inspect(caseroot=path)

    assert reciever.value == "42"


def test_xml_apply(fake_param_case):
    with pytest.raises(RuntimeError):  # This is not a real case
        s = XMLConfigParam("test")
        s.set_item("test")
        s.apply(fake_param_case)


def test_all_configurators_args_synced():

    for config_class in ForcingConfigRegistry.registered_types:
        config_class.check_input_params_synced()
        config_class.check_output_params_exist()


def test_all_configurators_smoke(fake_param_case, fake_forcing_product, monkeypatch):

    ## Set up some dummy args
    dummy_str = "123"
    dummy_date_range = ["2000-01-01", "2000-01-02"]
    dummy_date_range = pd.to_datetime(dummy_date_range)
    dummy_path = fake_param_case / "dummy_path"
    dummy_dir = fake_param_case
    dummy_path.touch()
    # DATM reads the data years from CESM's CDEPS, which isn't here.
    monkeypatch.setattr(
        datm,
        "_default_years",
        lambda srcroot, component, compset: {
            "DATM_YR_ALIGN": 1,
            "DATM_YR_START": 1958,
            "DATM_YR_END": 2023,
        },
    )

    ## Iterate through config classes
    for config_class in ForcingConfigRegistry.registered_types:
        # Test the init and configuration
        sig = inspect.signature(config_class.__init__)
        args = [p.name for p in sig.parameters.values() if p.name != "self"]
        ctor_args = {}
        for a in args:
            if a == "date_range":
                ctor_args[a] = dummy_date_range
            elif a == "boundaries":
                ctor_args[a] = ["south", "north", "west", "east"]
            elif a == "product_name":
                ctor_args[a] = "GLORYS"
            elif a == "ww3_obc_product_name":
                ctor_args[a] = "reference_waves"
            elif a == "cice_product_name":
                ctor_args[a] = "reference_ice"
            elif "filepath" in a:
                ctor_args[a] = dummy_path
            elif "dir" in a:
                ctor_args[a] = dummy_dir
            elif "forcing_product" in a:
                ctor_args[a] = fake_forcing_product
            elif a == "calendar":
                # Typed arg: the configurators expand it with asdict(), so the
                # generic dummy_str fallback below would not do.
                ctor_args[a] = NOLEAP
            elif a == "function_name":
                # configure() looks up this function's time sampling on product_name.
                ctor_args[a] = "get_glorys_data_from_rda"
            elif a == "function_args":
                # A dict of access-function args: configure() reads its freq.
                ctor_args[a] = {}
            else:
                ctor_args[a] = dummy_str
        instance = config_class(**ctor_args)
        instance.registry = SimpleNamespace(
            case=SimpleNamespace(
                caseroot=fake_param_case,
                ninst=1,
                compset_lname=dummy_str,
                cesmroot=dummy_dir,
                date_range=dummy_date_range,
            ),
            is_active=lambda name: False,
        )

        # Smoke test
        if hasattr(instance, "output_params") and any(
            isinstance(x, XMLConfigParam) for x in instance.output_params
        ):
            with pytest.raises(RuntimeError):
                instance.configure()
        elif any(isinstance(x, ConfigOutputParam) for x in instance.output_params):
            # ConfigOutputParam values are config.json-only derived values (dates,
            # product metadata, etc.) with no case-directory representation, so
            # they can't be round-tripped through inspect().
            instance.configure()
        else:
            instance.configure()

            # Test inspect (xml is trickier)
            inspect_instance = config_class.inspect(fake_param_case)
            assert inspect_instance == instance

        # Test serialize & unserialize
        ser = instance.serialize()
        deser_instance = config_class.deserialize(ser)
        assert instance == deser_instance


"""
Configurators are only smoke tested because the individual parts of the process are tested above and in test_forcing_configuration_registry.
The ONLY additional testing should be if any configuration has unique configuration that has additional complexity.
"""

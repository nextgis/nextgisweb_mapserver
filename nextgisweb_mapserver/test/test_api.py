import pytest
import transaction

from nextgisweb.pyramid.test import WebTestApp
from nextgisweb.resource.test import ResourceAPI
from nextgisweb.vector_layer import VectorLayer

from ..model import MapserverStyle

pytestmark = pytest.mark.usefixtures("ngw_resource_defaults", "ngw_auth_administrator")


@pytest.fixture(scope="module")
def layer():
    with transaction.manager:
        layer = VectorLayer(geometry_type="POINT").persist()
    yield layer.id


@pytest.mark.parametrize(
    "style, ok",
    (
        pytest.param("invalid", False, id="invalid"),
        pytest.param(MapserverStyle.default_style_xml("POINT"), True, id="POINT"),
        pytest.param(MapserverStyle.default_style_xml("LINESTRING"), True, id="LINESTRING"),
        pytest.param(MapserverStyle.default_style_xml("POLYGON"), True, id="POLYGON"),
    ),
)
def test_style(style, ok, layer, ngw_webtest_app: WebTestApp):
    data = {"resource": {"parent": {"id": layer}}, "mapserver_style": {"xml": style}}
    ResourceAPI().create_request("mapserver_style", data, status=201 if ok else 422)

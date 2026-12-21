import datetime
from io import BytesIO
from pkg_resources import resource_filename
from random import choice
from typing import Any

import mapscript
import sqlalchemy as sa
from lxml import etree
from lxml.builder import ElementMaker
from PIL import Image as PILImage
from sqlalchemy.orm import Mapped, mapped_column
from zope.interface import implementer

from nextgisweb.env import gettext, inject
from nextgisweb.lib.geometry import Geometry

from nextgisweb.feature_layer import (
    GEOM_TYPE,
    Feature,
    FeatureLayerMixin,
    IFeatureLayer,
    IFilterableFeatureLayer,
)
from nextgisweb.render import (
    IExtentRenderRequest,
    ILegendableStyle,
    IRenderableStyle,
    ITileRenderRequest,
)
from nextgisweb.resource import DataScope, Resource, ResourceScope, SColumn, Serializer
from nextgisweb.spatial_ref_sys import SRS

from nextgisweb_mapserver.component import MapserverComponent

from .util import check_style, xml_to_mapobj

# ColorBrewer
_RNDCOLOR = (
    (141, 211, 199),
    (255, 255, 179),
    (190, 186, 218),
    (251, 128, 114),
    (128, 177, 211),
    (253, 180, 98),
    (179, 222, 105),
    (252, 205, 229),
    (217, 217, 217),
    (188, 128, 189),
    (204, 235, 197),
    (255, 237, 111),
)


@implementer(IExtentRenderRequest, ITileRenderRequest)
class RenderRequest:
    def __init__(self, style: MapserverStyle, srs: SRS, cond: dict | None = None) -> None:
        self.style = style
        self.srs = srs
        self.params = dict[str, Any]()
        if cond is not None:
            if "filter" in cond:
                self.params["feature_filter"] = cond["filter"]

    def render_extent(
        self, extent: tuple[float, float, float, float], size: tuple[int, int]
    ) -> PILImage.Image | None:
        return self.style.render_image(self.srs, extent, size, **self.params)

    def render_tile(self, tile: tuple[int, int, int], size: int) -> PILImage.Image | None:
        extent = self.srs.tile_extent(tile)
        params = dict(self.params, padding=size // 2)
        return self.style.render_image(self.srs, extent, (size, size), **params)


@implementer((IRenderableStyle, ILegendableStyle))
class MapserverStyle(Resource):
    identity = "mapserver_style"
    cls_display_name = gettext("MapServer style")

    __scope__ = DataScope

    xml: Mapped[str] = mapped_column(sa.Unicode)

    @classmethod
    def check_parent(cls, parent: Resource) -> bool:
        if IFeatureLayer.providedBy(parent):
            assert isinstance(parent, FeatureLayerMixin)
            return parent.geometry_type != GEOM_TYPE.NONE
        return False

    @property
    def feature_layer(self) -> FeatureLayerMixin:
        return self.ensure_parent(FeatureLayerMixin)

    @property
    def srs(self) -> SRS | None:
        return self.feature_layer.srs

    def render_request(self, srs: SRS, cond: dict | None = None) -> RenderRequest:
        return RenderRequest(self, srs, cond)

    @classmethod
    def default_style_xml(
        cls, geometry_type: str, color: tuple[int, int, int] | None = None
    ) -> str:
        if color is None:
            color = choice(_RNDCOLOR)

        E = ElementMaker()

        style = E.style(
            E.color(dict(zip(("red", "green", "blue"), map(str, color)))),
            E.outlinecolor(red="64", green="64", blue="64"),
        )

        legend = E.legend(
            E.keysize(x="15", y="15"), E.label(E.size("12"), E.type("truetype"), E.font("regular"))
        )

        root = E.map(E.layer(E("class", style)), legend)

        if geometry_type in (
            GEOM_TYPE.POINT,
            GEOM_TYPE.MULTIPOINT,
            GEOM_TYPE.POINTZ,
            GEOM_TYPE.MULTIPOINTZ,
        ):
            symbol = E.symbol(
                E.type("ellipse"),
                E.name("circle"),
                E.points("1 1"),
                E.filled("true"),
            )

            root.insert(0, symbol)

            style.append(E.symbol("circle"))
            style.append(E.size("6"))

        return etree.tostring(root, pretty_print=True, encoding="unicode")

    def render_image(
        self,
        srs: SRS,
        extent: tuple[float, float, float, float],
        size: tuple[int, int],
        *,
        feature_filter: Any = None,  # noqa: ANN401
        padding: int = 0,
    ) -> PILImage.Image | None:
        res_x = (extent[2] - extent[0]) / size[0]
        res_y = (extent[3] - extent[1]) / size[1]

        extended = (
            extent[0] - res_x * padding,
            extent[1] - res_y * padding,
            extent[2] + res_x * padding,
            extent[3] + res_y * padding,
        )

        render_size = (size[0] + 2 * padding, size[1] + 2 * padding)

        target_box = (padding, padding, size[0] + padding, size[1] + padding)

        feature_layer = self.feature_layer
        feature_query = feature_layer.feature_query()

        if feature_filter is not None and IFilterableFeatureLayer.providedBy(feature_layer):
            filter_parser = feature_layer.filter_parser  # ty: ignore[missing-attribute]
            filter_program = filter_parser.parse(feature_filter)
            feature_query.set_filter_program(filter_program)

        feature_query.srs(srs)

        feature_query.intersects(Geometry.from_box(*extended, srid=srs.id))
        feature_query.geom()
        features = list(feature_query())

        if len(features) == 0:
            return None

        mapobj = self._mapobj(features)

        req = mapscript.OWSRequest()
        req.setParameter("bbox", ",".join(map(str, extended if padding else extent)))
        req.setParameter("width", str(render_size[0]))
        req.setParameter("height", str(render_size[1]))
        req.setParameter("srs", "EPSG:%d" % feature_layer.srs_id)
        req.setParameter("format", "image/png")
        req.setParameter("layers", "main")
        req.setParameter("request", "GetMap")
        req.setParameter("transparent", "TRUE")

        mapobj.loadOWSParameters(req)
        gdimg = mapobj.draw()

        buf = BytesIO()
        buf.write(gdimg.getBytes())
        buf.seek(0)

        img = PILImage.open(buf)

        return img.crop(target_box)

    def render_legend(self) -> BytesIO:
        mapobj = self._mapobj(features=[])
        gdimg = mapobj.drawLegend()

        buf = BytesIO()
        buf.write(gdimg.getBytes())
        buf.seek(0)

        return buf

    @inject()
    def _mapobj(
        self, features: list[Feature], *, mapserver: MapserverComponent = inject.arg()
    ) -> mapscript.mapObj:
        feature_layer = self.feature_layer
        fieldnames = [f.keyname for f in feature_layer.fields]

        E = ElementMaker()

        emap = etree.fromstring(self.xml)

        map_setup = [
            E.size(width="800", height="600"),
            E.maxsize("4096"),
            E.imagecolor(red="255", green="255", blue="255"),
            E.imagetype("PNG"),
            E.outputformat(
                E.name("png"),
                E.extension("png"),
                E.mimetype("image/png"),
                E.driver("AGG/PNG"),
                E.imagemode("RGBA"),
                E.formatoption("INTERLACE=OFF"),
            ),
            E.web(
                E.metadata(
                    E.item(key="wms_onlineresource", value="http://localhost/"),
                    E.item(key="wfs_onlineresource", value="http://localhost/"),
                    E.item(key="ows_title", value="nextgisweb"),
                    E.item(key="wms_enable_request", value="*"),
                    E.item(key="wms_srs", value="EPSG:3857"),
                    E.item(key="wms_allow_getmap_without_styles", value="true"),
                )
            ),
            E.extent(minx="-180", miny="-90", maxx="180", maxy="90"),
            E.projection("+init=epsg:4326"),
            E.fontset(mapserver.options["fontset"]),
            E.symbolset(resource_filename("nextgisweb_mapserver", "symbolset")),
        ]

        for i in reversed(map_setup):
            emap.insert(0, i)

        elayer = emap.find("./layer")
        assert elayer is not None

        layer_setup = [
            E.name("main"),
            E.type(
                {
                    GEOM_TYPE.POINT: "point",
                    GEOM_TYPE.LINESTRING: "line",
                    GEOM_TYPE.POLYGON: "polygon",
                    GEOM_TYPE.MULTIPOINT: "point",
                    GEOM_TYPE.MULTILINESTRING: "line",
                    GEOM_TYPE.MULTIPOLYGON: "polygon",
                    GEOM_TYPE.POINTZ: "point",
                    GEOM_TYPE.LINESTRINGZ: "line",
                    GEOM_TYPE.POLYGONZ: "polygon",
                    GEOM_TYPE.MULTIPOINTZ: "point",
                    GEOM_TYPE.MULTILINESTRINGZ: "line",
                    GEOM_TYPE.MULTIPOLYGONZ: "polygon",
                }[feature_layer.geometry_type]
            ),
            E.template("dummy.html"),
            E.projection("+init=epsg:3857"),
            E.extent(
                minx="-20037508.34", miny="-20037508.34", maxx="20037508.34", maxy="20037508.34"
            ),
            E.status("DEFAULT"),
        ]

        for e in reversed(layer_setup):
            elayer.insert(0, e)

        # PIXMAP & SVG markers: replace to rectangle
        for type_elem in emap.iterfind("./symbol/type"):
            if type_elem.text not in ("pixmap", "svg"):
                continue

            symbol = type_elem.getparent()
            assert symbol is not None
            image = symbol.find("./image")
            assert image is not None

            # TODO: Set path to SVG marker library
            # image.text = ...

            type_elem.text = "vector"
            image.tag = "points"
            image.text = "0 0 0 1 1 1 1 0 0 0"
            symbol.append(E.filled("true"))

        mapobj = xml_to_mapobj(emap)
        layer = mapobj.getLayer(0)

        items = ",".join(fieldnames)
        layer.setProcessingKey("ITEMS", items)

        layer.setProcessingKey("APPROXIMATION_SCALE", "full")
        layer.setProcessingKey("LABEL_NO_CLIP", "true")

        for f in features:
            # MapServer has problems while rendering 3D geometries and
            # geometries with duplicate points.
            assert isinstance(f.geom, Geometry)
            ogr_geom = f.geom.ogr
            ogr_geom.Set3D(False)
            ogr_geom.Simplify(0)
            shape = mapscript.shapeObj.fromWKT(ogr_geom.ExportToIsoWkt())

            shape.initValues(len(fieldnames))
            for i, fld in enumerate(fieldnames, start=0):
                v = f.fields[fld]

                if v is None:
                    # TODO: There is no other way to pass empty values
                    v = ""
                elif isinstance(v, str):
                    pass
                elif isinstance(v, bytes):
                    v = v.decode("utf-8")
                elif isinstance(v, datetime.date):
                    v = v.strftime(r"%Y-%m-%dT%H:%M:%S")
                else:
                    v = repr(v)

                shape.setValue(i, v)

            layer.addFeature(shape)

        return mapobj


DataScope.read.require(DataScope.read, attr="parent", cls=MapserverStyle)


class XmlAttr(SColumn):
    def get(self, srlzr: Serializer) -> str:
        return super().get(srlzr)

    def set(self, srlzr: Serializer, value: str, *, create: bool) -> None:
        check_style(value)
        super().set(srlzr, value, create=create)


class MapserverStyleSerializer(Serializer, resource=MapserverStyle):
    xml = XmlAttr(read=ResourceScope.read, write=ResourceScope.update)

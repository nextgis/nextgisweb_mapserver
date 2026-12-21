from nextgisweb.feature_layer import FeatureLayerMixin
from nextgisweb.jsrealm import jsentry
from nextgisweb.resource import Widget

from .model import MapserverStyle


class StyleWidget(Widget):
    resource = MapserverStyle
    operation = ("create", "update")
    amdmod = jsentry("@nextgisweb/mapserver/editor-widget")

    def config(self) -> dict:
        res = super().config()

        # TODO: Security
        if self.operation == "create":
            parent = self.obj.ensure_parent(FeatureLayerMixin)
            res["initialXml"] = MapserverStyle.default_style_xml(parent.geometry_type)

        return res

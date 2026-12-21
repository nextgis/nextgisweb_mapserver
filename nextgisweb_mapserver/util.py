from io import StringIO

import mapscript
from lxml import etree

from nextgisweb.env import gettext

from nextgisweb.core.exception import ValidationError

from .mapfile.keyword import Map, registry
from .mapfile.util import MapfileBuffer


def xml_to_mapobj(el: etree.Element) -> mapscript.mapObj:
    obj = Map().from_xml(el)
    buf = StringIO()
    obj.to_mapfile(MapfileBuffer(buf))
    val = buf.getvalue()
    return mapscript.fromstring(val)


def check_style(value: str) -> None:
    try:
        layer = etree.fromstring(value)
        root = Map.element_schema()
        root.set("datatypeLibrary", "http://www.w3.org/2001/XMLSchema-datatypes")
        relaxng = etree.RelaxNG(root)
        relaxng.assertValid(layer)

    except etree.XMLSyntaxError as e:
        raise ValidationError(gettext("XML syntax error: %s") % str(e))

    except etree.DocumentInvalid as e:
        raise ValidationError(gettext("XML schema error: %s") % str(e))

    for cls in registry:
        if hasattr(cls, "assert_valid"):
            tag = cls.name.lower()
            for el in layer.xpath("//%s" % tag):
                try:
                    cls.assert_valid(el)
                except Exception as e:
                    raise ValidationError("{0} within <{1}> tag".format(str(e), tag))

from pkg_resources import resource_filename

from nextgisweb.env import Component
from nextgisweb.lib.config import Option

_default_fontset = resource_filename("nextgisweb_mapserver", "fonts/fontset")


class MapserverComponent(Component):
    def setup_pyramid(self, config) -> None:  # noqa: ANN001
        from . import view  # noqa: F401

    # fmt: off
    option_annotations = ((
        Option("fontset", default=_default_fontset, doc=(
            "List of fonts in MAPFILE FONTSET format")),
    ))
    # fmt: on

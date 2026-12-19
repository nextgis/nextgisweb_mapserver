# // crater >= 2.4.0.dev0

from pathlib import Path

from ngwdocker import PackageBase
from ngwdocker.base import AppImage


class Package(PackageBase):
    pass


@AppImage.on_apt.handler
def on_apt(event):
    event.package(
        "cmake",
        "swig",
        "libfreetype6-dev",
        "libgeos-dev",
        "libproj-dev",
    )


@AppImage.on_virtualenv.handler
def on_virtualenv(event: AppImage.on_virtualenv) -> None:
    version = "8.4.0"
    archive = f"mapserver-{version}.tar.gz"
    tag = "rel-" + version.replace(".", "-")

    url = f"https://github.com/MapServer/MapServer/releases/download/{tag}/{archive}"
    url = event.context.get_url(url)

    event.recipe(Path(__file__).parent / "mapscript")
    event.prologue(f"mapscript_src=$(mapscript-requirement {url})")
    event.requirement("$mapscript_src", prepend=True)

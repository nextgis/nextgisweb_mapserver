# // crater >= 2.4.0.dev0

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

    event.prologue(
        'mapserver_tmp=$(mktemp -d /tmp/mapserver.XXXX)',
        "mapscript_src=$mapserver_tmp/build/src/mapscript/python",
    )

    event.prologue.subshell(
        "set -euxo pipefail",
        "url={}".format(url),
        "cd $mapserver_tmp",
        "curl -fsSL $url | tar zxf - --strip-components=1",
        "mkdir build && cd build",
        "cmake \\",
        "   -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DLINK_STATIC_LIBMAPSERVER=ON \\",
        "   -DWITH_PROTOBUFC=OFF -DWITH_FRIBIDI=OFF -DWITH_HARFBUZZ=OFF -DWITH_CAIRO=OFF \\",
        "   -DWITH_FCGI=OFF -DWITH_POSTGIS=OFF -DWITH_WFS=OFF -DWITH_WCS=OFF \\",
        "   -DWITH_LIBXML2=OFF -DWITH_PYTHON=ON ../ \\",
        "   > ../configure.out.txt && make",
    )

    event.requirement("$mapscript_src", prepend=True)

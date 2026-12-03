# // crater >= 2.3.0.dev2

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
def on_virtualenv(event):
    version = "8.4.0"
    archive = f"mapserver-{version}.tar.gz"
    tag = "rel-" + version.replace(".", "-")
    url = f"https://github.com/MapServer/MapServer/releases/download/{tag}/{archive}"
    url, _ = event.image.context.apt_mirror(url)
    event.before_install(
        "( : ",
        "    cd /tmp",
        "    curl -sSL {1} > {0}".format(archive, url),
        "    tar -zxf {0} && rm {0}".format(archive),
        "    mv mapserver-{0} mapserver && cd mapserver".format(version),
        "    mkdir build && cd build",
        "    cmake -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DLINK_STATIC_LIBMAPSERVER=ON "
        + "-DWITH_PROTOBUFC=OFF -DWITH_FRIBIDI=OFF -DWITH_HARFBUZZ=OFF -DWITH_CAIRO=OFF "
        + "-DWITH_FCGI=OFF -DWITH_POSTGIS=OFF -DWITH_WFS=OFF -DWITH_WCS=OFF -DWITH_LIBXML2=OFF "
        + "-DWITH_PYTHON=ON ../ > ../configure.out.txt && make",
        "    {}/bin/pip install --no-cache-dir src/mapscript/python".format(event.path),
        "    rm -rf /tmp/mapserver",
        ")",
    )

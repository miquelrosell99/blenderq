# Maintainer: Miquel Rosell <miquelrosell99@users.noreply.github.com>
pkgname=blenderq
pkgver=1.1.0
pkgrel=1
pkgdesc="Interactive terminal render queue for Blender shot folders"
arch=('any')
url="https://github.com/miquelrosell99/blenderq"
license=('AGPL-3.0-or-later')
depends=('python' 'blender' 'xorg-server-xvfb')
makedepends=('python-build' 'python-installer')
source=("$pkgname-$pkgver.tar.gz::$url/archive/v$pkgver.tar.gz")

build() {
  cd "$pkgname-$pkgver"
  python -m build --wheel --no-isolation
}

package() {
  cd "$pkgname-$pkgver"
  python -m installer --destdir="$pkgdir" dist/*.whl
}
sha256sums=('SKIP')

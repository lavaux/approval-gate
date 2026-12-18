# approval-gate: build, test, package (deb, tgz) and install.
#   make test | build | deb | dist | install | uninstall | enable | clean
# install defaults to PREFIX=$(HOME)/.local; `sudo make install PREFIX=/usr/local` also works.

NAME     := approval-gate
VERSION  := $(shell uv version --short)
ARCH     := $(shell dpkg --print-architecture 2>/dev/null || echo amd64)
PYTHON   ?= /usr/bin/python3
PREFIX   ?= $(HOME)/.local
MAINTAINER ?= Guilhem Lavaux <guilhem.lavaux@iap.fr>
WHEEL    := dist/approval_gate-$(VERSION)-py3-none-any.whl
PKG      := $(PYTHON) packaging/pkg.py
REQS     := build/requirements.txt
DOCS     := --doc README.md --doc PROTOCOL.md
STAGE    = $(PKG) stage --name $(NAME) --python $(PYTHON) --requirements $(REQS) \
           --wheel $(WHEEL) --entry approval-gate --unit contrib/approval-gate.service $(DOCS)

.PHONY: all test build deb dist install uninstall enable clean

all: build

test:
	uv run pytest -q

$(REQS): uv.lock pyproject.toml
	mkdir -p build
	uv export --quiet --frozen --no-dev --no-hashes --no-emit-project --extra daemon -o $@

build: $(WHEEL) $(REQS)

$(WHEEL): pyproject.toml $(shell find src -type f -not -path '*/__pycache__/*')
	uv build --quiet --wheel --out-dir dist

deb: build
	rm -rf build/deb
	$(STAGE) --root build/deb --prefix /usr
	$(PKG) control --root build/deb --name $(NAME) --version $(VERSION) --arch $(ARCH) \
	  --python $(PYTHON) --recommends libnotify-bin --recommends xdg-utils \
	  --maintainer "$(MAINTAINER)" \
	  --description "local approval gate: approve agent access requests in the browser"
	chmod -R u+rwX,go+rX,go-w build/deb
	dpkg-deb --root-owner-group --build build/deb dist/$(NAME)_$(VERSION)_$(ARCH).deb

dist: build
	rm -rf build/tgz
	$(STAGE) --root build/tgz/$(NAME)-$(VERSION) --prefix /usr/local
	install -m 0755 packaging/install-tgz.sh build/tgz/$(NAME)-$(VERSION)/install.sh
	tar -C build/tgz -czf dist/$(NAME)-$(VERSION)-$(ARCH).tar.gz $(NAME)-$(VERSION)

install: build
	$(STAGE) --root "$(DESTDIR)" --prefix $(PREFIX)
	@echo "installed under $(DESTDIR)$(PREFIX). Start the daemon with: make enable"

enable:
	systemctl --user daemon-reload
	systemctl --user enable --now approval-gate.service

uninstall:
	@# Only touch systemd if the unit being removed is the one systemd would load.
	@if [ -e "$(PREFIX)/share/systemd/user/approval-gate.service" ] || \
	    [ -e "$(PREFIX)/lib/systemd/user/approval-gate.service" ]; then \
	  systemctl --user disable --now approval-gate.service 2>/dev/null || true; fi
	$(PKG) unstage --prefix $(PREFIX) --name $(NAME) --entry approval-gate \
	  --unit contrib/approval-gate.service

clean:
	rm -rf build dist

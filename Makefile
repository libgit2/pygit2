.PHONY: build html

build:
	OPENSSL_VERSION=3.5.10 LIBSSH2_VERSION=1.11.1 LIBGIT2_VERSION=1.9.8 sh build.sh

html: build
	make -C docs html

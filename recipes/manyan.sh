# A plain build: the profile-guided one would run Manyan's test suites.
make -B -C "$SRC" manyan PGO_TOOLS=
cp "$SRC/manyan" "$PKG/bin/manyan"

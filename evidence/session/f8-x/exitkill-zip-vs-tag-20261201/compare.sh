#!/bin/bash
# Read-only: compare the live deploy's proot-5.1.107.92.zip with git tag v5.1.107.92 (7266fb3e) file by file.
# usage: compare.sh <zip> <git dir holding the tag> <scratch dir>
set -e; Z=$1; G=$2; S=$3; mkdir -p "$S/zip" "$S/tag"
unzip -q "$Z" -d "$S/zip"
git -C "$G" archive --prefix=proot-5.1.107.92/ v5.1.107.92 | tar -x -C "$S/tag"
for t in zip tag; do (cd "$S/$t" && find . -type f | sort | xargs sha256sum) > "$S/$t.sums"; done
diff "$S/zip.sums" "$S/tag.sums" && echo "content identical"
diff <(cd "$S/zip" && find . -printf '%y %p\n' | sort) <(cd "$S/tag" && find . -printf '%y %p\n' | sort) && echo "paths+types identical"
diff <(cd "$S/zip" && find . -type f -perm -u+x | sort) <(cd "$S/tag" && find . -type f -perm -u+x | sort) && echo "exec bits identical"

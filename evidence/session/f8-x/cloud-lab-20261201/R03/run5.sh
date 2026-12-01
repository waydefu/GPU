#!/bin/bash
for r in 1 2; do for sl in 0 1 50000 1000000; do ./slack $sl 10 2000; ./slack $sl 1000 1000; done; done

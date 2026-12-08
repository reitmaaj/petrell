from setuptools import setup

setup(packages=["cat89"], cffi_modules=["cat89/_build.py:ffibuilder"])

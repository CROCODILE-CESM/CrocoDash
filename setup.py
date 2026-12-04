from setuptools import setup

if __name__ == "__main__":
    setup(
        name="CrocoDash",
        packages=["CrocoDash"],
        version="1.0.0",
        package_dir={"CrocoDash": "CrocoDash"},
        package_data={"CrocoDash": ["static/*"]},
        extras_require={"explore": ["fastapi>=0.110", "uvicorn[standard]>=0.29"]},
        entry_points={
            "console_scripts": [
                "crocodash=CrocoDash.cli:main",
            ],
        },
    )

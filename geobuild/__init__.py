"""GeoBuild Django project package.

Uses mysqlclient when available and transparently falls back to PyMySQL
if native C compilation is unavailable on Windows.
"""
try:
    import MySQLdb  # noqa: F401
except ImportError:
    try:
        import pymysql

        pymysql.install_as_MySQLdb()
    except ImportError:
        pass

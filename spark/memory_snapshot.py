"""PySpark version of bae.core.pipeline.memory_cells, for the full history of every firm (run on EMR or Glue from
the monthly DAG). Same output: one row per (memory cell, account) with its count.

    spark-submit spark/memory_snapshot.py s3://.../reviews/ s3://.../memory/"""

from __future__ import annotations

import sys

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F

ACCENTS, PLAIN = "àâäáãåçéèêëíìîïñóòôöõúùûüýÿœ", "aaaaaaceeeeiiiinooooouuuuyyo"
LEGAL = r"\b(sas|sasu|sarl|sa|eurl|sci|ltd|gmbh|inc|france|fr|eu)\b"


def supplier_key(col: Column) -> Column:
    """Same rule as bae.core.text.supplier_key, in Spark SQL functions so it runs in the JVM (no Python UDF)."""
    s = F.translate(F.lower(col), ACCENTS, PLAIN)
    s = F.regexp_replace(s, "[^a-z0-9 ]+", " ")
    s = F.regexp_replace(s, LEGAL, " ")
    return F.trim(F.regexp_replace(s, "\\s+", " "))


def memory_cells(reviews: DataFrame) -> DataFrame:
    r = reviews.withColumn("supplier_key", supplier_key(F.col("supplier")))
    cells = [F.concat_ws("|", F.lit("fh"), "firm", "model_top"), F.concat_ws("|", F.lit("dh"), "dossier", "model_top"),
             F.concat_ws("|", F.lit("fs"), "firm", "supplier_key", "model_top"), F.concat_ws("|", F.lit("ds"), "dossier", "supplier_key", "model_top")]
    parts = [r.select(c.alias("cell"), "account") for c in cells]
    out = parts[0]
    for p in parts[1:]:
        out = out.unionByName(p)
    return out.groupBy("cell", "account").agg(F.count("*").alias("n")).orderBy("cell", "account")


if __name__ == "__main__":
    spark = SparkSession.builder.appName("bae-memory-snapshot").getOrCreate()
    src, dst = sys.argv[1], sys.argv[2]
    reviews = spark.read.parquet(src) if src.endswith("/") or src.endswith(".parquet") else spark.read.option("header", True).csv(src)
    memory_cells(reviews).write.mode("overwrite").parquet(dst)

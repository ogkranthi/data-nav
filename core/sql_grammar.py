"""SQLite SELECT grammar in GBNF format for Fireworks Grammar Mode.

This grammar constrains the model to only produce syntactically valid
SQLite SELECT statements. Fireworks modifies token sampling at the
decoding level — the model physically cannot emit invalid SQL.

Covers: SELECT, FROM, JOIN, WHERE, GROUP BY, HAVING, ORDER BY, LIMIT,
aggregate functions, ROUND, string concatenation, column aliases.
"""

SQLITE_SELECT_GRAMMAR = r"""
root ::= select-stmt

select-stmt ::= "SELECT " select-list " FROM " from-clause where-clause group-clause having-clause order-clause limit-clause

select-list ::= select-item (", " select-item)*

select-item ::= expr alias

expr ::= round-expr | agg-expr | concat-expr | col-ref | star

star ::= "*"

round-expr ::= "ROUND(" (agg-expr | col-ref) ", " digits ")"

agg-expr ::= agg-fn "(" (star | distinct-col | col-ref) ")"

distinct-col ::= "DISTINCT " col-ref

agg-fn ::= "COUNT" | "SUM" | "AVG" | "MIN" | "MAX"

concat-expr ::= concat-part " || " concat-part (" || " concat-part)*

concat-part ::= col-ref | str-lit

col-ref ::= (ident ".")? ident

alias ::= " AS " ident | " as " ident | ""

from-clause ::= table-ref join-list

table-ref ::= ident (" " ident)?

join-list ::= join* | ""

join ::= " JOIN " table-ref " ON " col-ref " = " col-ref | " INNER JOIN " table-ref " ON " col-ref " = " col-ref | " LEFT JOIN " table-ref " ON " col-ref " = " col-ref

where-clause ::= " WHERE " cond-list | ""

cond-list ::= cond (cond-sep cond)*

cond-sep ::= " AND " | " OR "

cond ::= col-ref " " cmp-op " " val | col-ref " IN (" val-list ")" | col-ref " LIKE " str-lit | col-ref " NOT LIKE " str-lit | col-ref " BETWEEN " val " AND " val | col-ref " IS NULL" | col-ref " IS NOT NULL" | "(" cond-list ")" | "NOT " cond

cmp-op ::= "=" | "!=" | "<>" | "<" | ">" | "<=" | ">="

val ::= num | str-lit | col-ref | "NULL"

num ::= "-"? digits ("." digits)?

digits ::= [0-9]+

str-lit ::= "'" str-chars "'"

str-chars ::= [^']*

val-list ::= val (", " val)*

group-clause ::= " GROUP BY " col-ref (", " col-ref)* | ""

having-clause ::= " HAVING " cond-list | ""

order-clause ::= " ORDER BY " ord-item (", " ord-item)* | ""

ord-item ::= (col-ref | ident) sort-dir

sort-dir ::= " ASC" | " DESC" | ""

limit-clause ::= " LIMIT " digits | ""

ident ::= [a-zA-Z_] [a-zA-Z0-9_]*
""".strip()


GRAMMAR_RESPONSE_FORMAT = {
    "type": "grammar",
    "grammar": SQLITE_SELECT_GRAMMAR,
}

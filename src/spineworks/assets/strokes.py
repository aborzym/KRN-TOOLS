import csv
import re
import sys

######################################


def checktoken(str):
    if re.search(r"^!", str):
        type = "l"
    elif re.search(r"^\*", str):
        type = "i"
    elif re.search(r"^\.", str):
        type = "n"
    elif re.search(r"^\=", str):
        type = "m"
    else:
        type = "d"

    return type


#######################################


def nonLocalEmpty(list):
    for t in list:
        emptycheck = 0
        if re.search(r"^!$", t):
            pass
        else:
            emptycheck += 1

        if emptycheck > 0:
            return True


#######################################

argv = sys.argv
# filecontent =
with open(argv[1], encoding="utf-8", newline="") as source:
    data = list(csv.reader(source, delimiter="\t"))
spinecount = 0

l = 0
while l < len(data):
    spinecount = max(spinecount, len(data[l]))
    l += 1

print(f"spinecount = {spinecount}", file=sys.stderr)

line = 0
spine = 0
changes = 0
position = None
while len(data[line]) <= spinecount:
    strokeON = "OFF"
    while line < len(data):
        if len(data[line]) <= spine:
            line += 1
            continue
        else:
            checkMatch = re.search(
                r"!LO:TX:[iB]?:?([ab])?:?[iB]?:?t=\|:?p?r?o?b?l?e?m?$", data[line][spine]
            )
            if checkMatch:
                position = checkMatch.group(1) if checkMatch else None
                strokeON = "ON"
                data[line][spine] = "!"
                changes += 1
                line += 1
                continue

            if strokeON == "ON" and checktoken(data[line][spine]) == "d":
                data[line][spine] += "|"
                print(f"position found:{position}", file=sys.stderr)
                if position == "a":
                    data[line][spine] += ">"
                elif position == "b":
                    data[line][spine] += "<"
                strokeON = "OFF"

            line += 1

    line = 0
    spine += 1
    if spine >= spinecount:
        break

rdfStroke = 0
catline = []
rdfIndex = 0
i = 0
while i < len(data):
    if re.search(r"^\!\!\!RDF\*\*", data[i][0]):
        if re.search(r"\| = vertical stroke", data[i][0]):
            rdfStroke += 1
        else:
            rdfIndex = i
    if nonLocalEmpty(data[i]):
        catline.append("\t".join(map(str, data[i])))
    i += 1


if changes > 0:
    if rdfStroke == 0:
        if rdfIndex > 0:
            catline.insert(rdfIndex, "!!!RDF**kern: | = vertical stroke")
        else:
            catline.append("!!!RDF**kern: | = vertical stroke")
    print(argv[1], file=sys.stderr)

print("\n".join(map(str, catline)))

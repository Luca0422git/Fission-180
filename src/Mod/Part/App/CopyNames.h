// SPDX-License-Identifier: LGPL-2.1-or-later
// FISSION180: this file is not in FreeCAD (docs/fission180/core-patches.md #53)

#ifndef PART_COPYNAMES_H
#define PART_COPYNAMES_H

#include <utility>
#include <vector>

#include <Mod/Part/PartGlobal.h>

namespace App
{
class DocumentObject;
}

namespace Part
{

/** Gives the shapes of copied objects the element names of the shapes they were copied from.
 *
 * App::Document::copyObject() copies the shapes but not the names of their faces, edges and corners: those
 * say which steps an element comes from, by the steps' object numbers, and a copy has other numbers. So every
 * copied step had to be computed again only to be named. Here the names are written anew with the copies'
 * numbers, in the string table of the copy's document, as computing the copies would write them.
 *
 * \param pairs all objects that were copied, each with its copy (a number that belongs to none of them stays)
 * \return for each pair: true if every shape of the copy has all names of its original now (also when the
 * original has none). Nothing is changed where that is not possible.
 */
PartExport std::vector<bool> copyElementNames(
    const std::vector<std::pair<App::DocumentObject*, App::DocumentObject*>>& pairs
);

}  // namespace Part

#endif  // PART_COPYNAMES_H

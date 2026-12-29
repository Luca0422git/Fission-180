// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 The Fission 180 authors                            *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

// FISSION180: new file (docs/fission180/core-patches.md #40)

#ifndef PLANEGCS_SPARSEPIVQR_H
#define PLANEGCS_SPARSEPIVQR_H

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstdint>
#include <limits>
#include <numeric>
#include <vector>

#include <Eigen/Core>
#include <Eigen/QR>

namespace GCS
{

/// Which columns of a row (or rows of a column) may hold something else than zero
class NonZeros
{
public:
    void resize(Eigen::Index lines, Eigen::Index places)
    {
        words = static_cast<std::size_t>((places + 63) / 64);
        bits.assign(words * static_cast<std::size_t>(lines), 0);
    }

    void set(Eigen::Index line, Eigen::Index place)
    {
        at(line)[place >> 6] |= std::uint64_t(1) << (place & 63);
    }

    /// adds the places of a line to a set of them
    void merge(std::uint64_t* into, Eigen::Index line) const
    {
        const std::uint64_t* from = at(line);
        for (std::size_t w = 0; w < words; ++w) {
            into[w] |= from[w];
        }
    }

    template<typename Function>
    void each(const std::uint64_t* from, const Function& function) const
    {
        for (std::size_t w = 0; w < words; ++w) {
            for (std::uint64_t left = from[w]; left != 0; left &= left - 1) {
                function(static_cast<Eigen::Index>(w * 64 + std::countr_zero(left)));
            }
        }
    }

    template<typename Function>
    void each(Eigen::Index line, const Function& function) const
    {
        each(at(line), function);
    }

    std::uint64_t* at(Eigen::Index line)
    {
        return bits.data() + static_cast<std::size_t>(line) * words;
    }

    const std::uint64_t* at(Eigen::Index line) const
    {
        return bits.data() + static_cast<std::size_t>(line) * words;
    }

    std::size_t wordCount() const
    {
        return words;
    }

private:
    std::size_t words = 0;
    std::vector<std::uint64_t> bits;
};

/** The QR decomposition of Eigen::FullPivHouseholderQR for a matrix that is nearly all zeros.
 *
 * The matrix of a sketch has a few values in each row (a constraint knows its own curves only), but
 * FullPivHouseholderQR looks at and calculates every element in every step: O(n^3), most of a second for
 * a sketch of 200 curves. Here the same steps are made (the biggest element left is the pivot, the first
 * one by column and row where several are equally big), and only the elements that are not zero take part.
 *
 * The answer is the same one to the last bit, not only a decomposition as good: which constraints are
 * called redundant depends on the order of the pivots, and that on the last bit where two elements are
 * equally big but for rounding. So sums are added up in the order in which Eigen adds them (pairs of two
 * doubles, see sum4 and sum2). Where Eigen is built for wider registers the last bit can differ.
 *
 * Rows and columns do not change places in the memory: rowAt / colAt tell which one stands at a place of
 * the decomposed matrix, rowPlace / colPlace where one stands.
 */
class SparsePivQR
{
public:
    using Index = Eigen::Index;

    /// Decomposes the matrix (or a block or the transpose of one)
    template<typename Derived>
    void compute(const Eigen::MatrixBase<Derived>& matrix)
    {
        qr = matrix;
        rowsNum = qr.rows();
        colsNum = qr.cols();
        permutation.setIdentity(colsNum);
        nonzeroPivots = std::min(rowsNum, colsNum);
        maxPivot = 0.0;
        startPlaces();
        if (!qr.allFinite()) {
            // (a curve of no length, for example: nothing here is made for that)
            const Eigen::FullPivHouseholderQR<Eigen::MatrixXd> dense(qr);
            qr = dense.matrixQR();
            permutation = dense.colsPermutation();
            nonzeroPivots = dense.nonzeroPivots();
            maxPivot = dense.maxPivot();
            return;
        }

        const Index size = nonzeroPivots;
        const double precision = std::numeric_limits<double>::epsilon() * double(size);
        inRow.resize(rowsNum, colsNum);
        inColumn.resize(colsNum, rowsNum);
        for (Index col = 0; col < colsNum; ++col) {
            const double* column = data(col);
            for (Index row = 0; row < rowsNum; ++row) {
                if (column[row] != 0.0) {
                    inRow.set(row, col);
                    inColumn.set(col, row);
                }
            }
        }

        // the biggest element of the column at a place, and the place of the first row that has it
        best.assign(colsNum, 0.0);
        bestPlace.assign(colsNum, 0);
        for (Index j = 0; j < colsNum; ++j) {
            findBest(j, 0);
        }

        double biggest = 0.0;
        for (Index k = 0; k < size; ++k) {
            Index pivotCol = k;
            for (Index j = k + 1; j < colsNum; ++j) {
                if (best[j] > best[pivotCol]) {
                    pivotCol = j;
                }
            }
            if (k == 0) {
                biggest = best[pivotCol];
            }
            if (best[pivotCol] <= biggest * precision) {
                nonzeroPivots = k;  // nothing but zeros is left
                break;
            }

            swapRows(k, bestPlace[pivotCol]);
            if (pivotCol != k) {
                std::swap(colAt[k], colAt[pivotCol]);
                std::swap(best[k], best[pivotCol]);
                std::swap(bestPlace[k], bestPlace[pivotCol]);
                colPlace[colAt[k]] = k;
                colPlace[colAt[pivotCol]] = pivotCol;
                permutation.applyTranspositionOnTheRight(k, pivotCol);
            }

            const double tau = makeHouseholder(k);
            maxPivot = std::max(maxPivot, std::abs(data(colAt[k])[rowAt[k]]));
            applyHouseholder(k, tau);
        }
    }

    void setThreshold(double value)
    {
        threshold = value;
    }

    Index rank() const
    {
        const double least = std::abs(maxPivot) * threshold;
        Index result = 0;
        for (Index i = 0; i < nonzeroPivots; ++i) {
            result += (std::abs(data(colAt[i])[rowAt[i]]) > least);
        }
        return result;
    }

    Index rows() const
    {
        return rowsNum;
    }

    Index cols() const
    {
        return colsNum;
    }

    /// The upper triangle R (as many rows as there are pivots)
    Eigen::MatrixXd matrixR() const
    {
        const Index size = std::min(rowsNum, colsNum);
        Eigen::MatrixXd result = Eigen::MatrixXd::Zero(size, colsNum);
        for (Index col = 0; col < colsNum; ++col) {
            const double* column = data(colAt[col]);
            double* into = result.data() + col * size;
            for (Index row = 0; row <= col && row < size; ++row) {
                into[row] = column[rowAt[row]];
            }
        }
        return result;
    }

    const Eigen::PermutationMatrix<Eigen::Dynamic, Eigen::Dynamic>& colsPermutation() const
    {
        return permutation;
    }

private:
    struct Element
    {
        Index row;      // in the memory
        Index offset;   // counted from the place below the pivot
        double value;   // of the Householder vector
        double scaled;  // the same, times tau
    };

    double* data(Index col)
    {
        return qr.data() + col * rowsNum;
    }

    const double* data(Index col) const
    {
        return qr.data() + col * rowsNum;
    }

    void startPlaces()
    {
        rowAt.resize(rowsNum);
        colAt.resize(colsNum);
        std::iota(rowAt.begin(), rowAt.end(), Index(0));
        std::iota(colAt.begin(), colAt.end(), Index(0));
        rowPlace = rowAt;
        colPlace = colAt;
    }

    // the biggest element of the column at place j, in the rows from the given place on
    void findBest(Index j, Index firstPlace)
    {
        const double* column = data(colAt[j]);
        double value = 0.0;
        Index place = firstPlace;
        inColumn.each(colAt[j], [&](Index row) {
            const Index here = rowPlace[row];
            const double size = std::abs(column[row]);
            if (here >= firstPlace && (size > value || (size == value && size != 0.0 && here < place))) {
                value = size;
                place = here;
            }
        });
        best[j] = value;
        bestPlace[j] = place;
    }

    void swapRows(Index k, Index pivotRow)
    {
        if (pivotRow == k) {
            return;
        }
        const Index moved = rowAt[k];
        rowAt[k] = rowAt[pivotRow];
        rowAt[pivotRow] = moved;
        rowPlace[rowAt[k]] = k;
        rowPlace[moved] = pivotRow;
        // the element in the row that went down may have been the first of the biggest of its column
        inRow.each(moved, [&](Index col) {
            const Index j = colPlace[col];
            if (j >= k && best[j] != 0.0 && std::abs(data(col)[moved]) == best[j]) {
                findBest(j, k);
            }
        });
    }

    // The sum of terms (at their places in a vector of the given size), in the order of Eigen's redux
    template<typename Term>
    double sum4(Index size, const Term& term) const
    {
        const Index even = size / 2 * 2;
        const Index four = size / 4 * 4;
        double part[4] = {0.0, 0.0, 0.0, 0.0};
        double last[2] = {0.0, 0.0};
        double tail = 0.0;
        for (const Element& element : below) {
            if (element.offset < four) {
                part[element.offset & 3] += term(element);
            }
            else if (element.offset < even) {
                last[element.offset & 1] = term(element);
            }
            else {
                tail = term(element);
            }
        }
        return (((part[0] + part[2]) + last[0]) + ((part[1] + part[3]) + last[1])) + tail;
    }

    // ... and in the order of Eigen's product of a matrix and a vector
    double sum2(Index size, const double* column) const
    {
        const Index even = size / 2 * 2;
        double part[2] = {0.0, 0.0};
        double tail = 0.0;
        for (const Element& element : below) {
            const double term = element.value * column[element.row];
            if (element.offset < even) {
                part[element.offset & 1] += term;
            }
            else {
                tail = term;
            }
        }
        return (part[0] + part[1]) + tail;
    }

    double makeHouseholder(Index k)
    {
        double* column = data(colAt[k]);
        double& pivot = column[rowAt[k]];
        below.clear();
        inColumn.each(colAt[k], [&](Index row) {
            if (rowPlace[row] > k && column[row] != 0.0) {
                below.push_back({row, rowPlace[row] - k - 1, column[row], 0.0});
            }
        });
        std::sort(below.begin(), below.end(), [](const Element& a, const Element& b) {
            return a.offset < b.offset;
        });
        const double tailSqNorm = sum4(rowsNum - k - 1, [](const Element& e) {
            return e.value * e.value;
        });
        if (tailSqNorm <= std::numeric_limits<double>::min()) {
            below.clear();
            return 0.0;
        }
        double beta = std::sqrt(pivot * pivot + tailSqNorm);
        if (pivot >= 0.0) {
            beta = -beta;
        }
        const double tau = (beta - pivot) / beta;
        for (Element& element : below) {
            element.value /= pivot - beta;
            element.scaled = tau * element.value;
        }
        pivot = beta;
        return tau;
    }

    void applyHouseholder(Index k, double tau)
    {
        const Index size = rowsNum - k - 1;
        const Index pivotRow = rowAt[k];
        // the columns that have something in one of these rows (all others stay as they are)
        touched.assign(inRow.wordCount(), 0);
        inRow.merge(touched.data(), pivotRow);
        for (const Element& element : below) {
            inRow.merge(touched.data(), element.row);
        }
        inRow.each(touched.data(), [&](Index col) {
            const Index j = colPlace[col];
            if (j <= k) {
                return;
            }
            if (tau != 0.0) {
                double* column = data(col);
                // (a product with one column only is a dot product for Eigen)
                double sum = colsNum == k + 2
                    ? sum4(size, [column](const Element& e) { return e.value * column[e.row]; })
                    : sum2(size, column);
                sum += column[pivotRow];
                column[pivotRow] -= tau * sum;
                inColumn.set(col, pivotRow);
                for (const Element& element : below) {
                    column[element.row] -= sum * element.scaled;
                    inColumn.set(col, element.row);
                }
            }
            findBest(j, k + 1);
        });
        // (nothing is taken out again: a zero in the list costs a look at it, no more)
        if (tau != 0.0) {
            for (const Element& element : below) {
                std::copy(touched.begin(), touched.end(), inRow.at(element.row));
            }
        }
    }

    Eigen::MatrixXd qr;
    Index rowsNum = 0;
    Index colsNum = 0;
    std::vector<Index> rowAt;
    std::vector<Index> rowPlace;
    std::vector<Index> colAt;
    std::vector<Index> colPlace;
    NonZeros inRow;
    NonZeros inColumn;
    std::vector<double> best;
    std::vector<Index> bestPlace;
    std::vector<Element> below;
    std::vector<std::uint64_t> touched;
    Eigen::PermutationMatrix<Eigen::Dynamic, Eigen::Dynamic> permutation;
    Index nonzeroPivots = 0;
    double maxPivot = 0.0;
    double threshold = 0.0;
};

}  // namespace GCS

#endif  // PLANEGCS_SPARSEPIVQR_H

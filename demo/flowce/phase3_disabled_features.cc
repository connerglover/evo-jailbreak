// Giac's full-double mode retains references to disabled CE features.
// A call here is a port defect: fail visibly instead of returning fake math.
#include "giacPCH.h"
#include "kdisplay.h"

namespace xcas { tableur * sheetptr = nullptr; }
namespace giac {
void makespreadsheetmatrice(matrice &, const context *) { __builtin_trap(); }
bool iscell(const gen &, int &, int &, const context *) { __builtin_trap(); }
matrice extractmatricefromsheet(const matrice &, bool) { __builtin_trap(); }
gen _scatterplot(const gen &, const context *) { __builtin_trap(); }
}

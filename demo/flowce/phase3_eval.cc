// Minimal real Giac entry for the Phase 3 ARM link probe. The host v2.4
// comparison corpus supplies these expected strings; this is not an Evo app.
#include "giacPCH.h"
#include <string.h>

giac::context *contextptr = nullptr;
extern "C" volatile unsigned phase3_pass_mask;
volatile unsigned phase3_pass_mask = 0;

static void check(unsigned bit, const char *expression, const char *expected) {
    giac::gen value(expression, contextptr);
    value = giac::eval(value, giac::eval_level(contextptr), contextptr);
    std::string output = value.print(contextptr);
    if (strcmp(output.c_str(), expected) == 0) phase3_pass_mask |= bit;
}

extern "C" int main() {
    contextptr = new giac::context;
    giac::epsilon(contextptr) = 1e-5;
    giac::angle_radian(1, contextptr);
    check(1, "1+1", "2");
    check(2, "factor(x^2-1)", "(x-1)*(x+1)");
    check(4, "diff(x^3,x)", "3*x^2");
    check(8, "integrate(x,x)", "x^2/2");
    return phase3_pass_mask == 15 ? 0 : 1;
}

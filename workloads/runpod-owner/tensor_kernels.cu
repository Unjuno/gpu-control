// Compiled from this immutable image at build time. No user PTX or source.
extern "C" __global__ void tensor(unsigned op, unsigned rows, unsigned cols,
                                   unsigned inner, unsigned other_rows,
                                   const float *a, const float *b, float *out) {
    const unsigned i = blockIdx.x * blockDim.x + threadIdx.x;
    if (op == 5 || op == 10) {
        // One thread per row. Both passes are linear in the input size.
        if (i >= rows) return;
        const unsigned base = i * cols;
        float reduction = op == 5 ? a[base] : 0.0f;
        for (unsigned j = 0; j < cols; ++j)
            reduction = op == 5 ? fmaxf(reduction, a[base+j]) : reduction + a[base+j];
        if (op == 10) reduction /= cols;
        float total = 0.0f;
        for (unsigned j = 0; j < cols; ++j) {
            float v = a[base+j] - reduction;
            out[base+j] = op == 5 ? expf(v) : v;
            total += op == 5 ? out[base+j] : v*v;
        }
        float scale = op == 5 ? 1.0f / total : 1.0f / sqrtf(total / cols + 1e-5f);
        for (unsigned j = 0; j < cols; ++j) out[base+j] *= scale;
        return;
    }
    if (i >= rows*cols) return;
    if (op == 2) {
        float sum = 0.0f;
        for (unsigned k = 0; k < inner; ++k)
            sum = fmaf(a[(i / cols) * inner + k], b[k * cols + i % cols], sum);
        out[i] = sum;
    } else if (op == 3 || op == 9) {
        const float rhs = b[other_rows == 1 ? i % cols : i];
        out[i] = op == 3 ? a[i] + rhs : a[i] * rhs;
    } else if (op == 6) {
        out[i] = a[(i % cols) * rows + i / cols];
    } else if (op == 4) {
        out[i] = 0.5f * a[i] * (1.0f + erff(0.7071067811865475f * a[i]));
    } else if (op == 11) {
        out[i] = a[i] / (1.0f + expf(-a[i]));
    }
}

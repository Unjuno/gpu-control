# ADR 0414: Require exact integer provider result fields

Provider result JSON is untrusted input. Python numeric equality treats
`False` as equal to integer zero and `100.0` as equal to integer 100. Kaggle
result validation used equality alone for the reported exit status and fixed
training-step count. Hugging Face ZeroGPU result validation used equality alone
for the reported exit code. The normalized observation then emitted canonical
integer success values, hiding the malformed source values.

Require exact `int` types before accepting these provider fields: Kaggle's
`exit_status == 0` and `steps == 100`, and Hugging Face's `exit_code == 0`.
Keep all other provider-specific result validation local. Do not alter the
normalized observation schema or public error messages.

Regression tests cover booleans and integral floats at each affected boundary.

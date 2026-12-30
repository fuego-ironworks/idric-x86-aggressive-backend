module StructuredMain

import Backend.A64.Structured
import Backend.Structured.Codegen
import Compiler.Common
import Idris.Driver

main : IO ()
main = mainWithCodegens [("structured", structured_codegen emit_a64)]

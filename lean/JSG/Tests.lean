import JSG.Tests.Smoke
import JSG.Tests.Mutants
import JSG.Tests.Calibration
import JSG.Tests.ConcreteLoader
import JSG.Tests.Differential
import JSG.Tests.Gamers
import JSG.Tests.Readings

/-!
Root of the test modules, for the axiom audit (`lean/AxiomAudit.lean`). Import every
file in `JSG/Tests/` here, except the Comparator fixtures in `JSG/Tests/Comparator/`,
which can't be imported together: the challenge, the solution and the mutant each declare
`double_eq`. The audit fails if a test file on disk isn't imported.
-/

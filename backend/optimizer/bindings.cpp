#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "selector.hpp"

namespace py = pybind11;

PYBIND11_MODULE(_native, module) {
    py::class_<judging::Candidate>(module, "Candidate")
        .def(py::init<int, int, int, int>(), py::arg("team_number"), py::arg("table_number"),
             py::arg("submitted"), py::arg("pending"));
    module.def("select_batch", &judging::select_batch, py::arg("candidates"), py::arg("size"),
               py::arg("history") = judging::History{},
               py::call_guard<py::gil_scoped_release>());
}

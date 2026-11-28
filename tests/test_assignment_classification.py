"""Title hints classify work, without changing baseline timing assumptions."""

import pytest

from workload_planner.assignment_classification import infer_title_type


@pytest.mark.parametrize("title, expected", [
    ("Quiz 2: Limits", "quiz"),
    ("2nd 1-1 In Person Oral Quiz", "quiz"),
    ("Reading Quiz: Chapter 4", "quiz"),
    ("Discussion Board 3", "discussion"),
    ("Week 2 Discussion Post", "discussion"),
    ('Assignment: Read Introduction to "An Immense World"', "reading"),
    ('Assignment: Read Chapter 2 of "An Immense World"', "reading"),
    ("Assigned Reading: Social Inequality", "reading"),
    ("  READ\tCHAPTER 3  ", "reading"),
    ("Written Homework #10: Change of Variables", "homework"),
    ("HW10: Integrals", "homework"),
    ("HW #2", "homework"),
    ("Problem Set 5", "homework"),
    ("Sigma Notation Review Problems", "homework"),
    ("Practice Problems: Derivatives", "homework"),
    ("Worksheet 4", "homework"),
    ("Argumentative Essay", "essay"),
    ("Research Paper: Social Inequality", "essay"),
    ("Programming Assignment 2", "programming"),
    ("Coding Exercise: Lists", "programming"),
    ("Implement a binary search", "programming"),
    ("Programming Homework 3", "programming"),
    ("Homework: Research Paper", "essay"),
])
def test_clear_title_signals(title, expected) -> None:
    assert infer_title_type(title) == expected


@pytest.mark.parametrize("title", [
    "Assignment 4", "Chapter 2", "Final Project", "MATLAB Live Script Upload",
    "Quiz Review", "Review for Quiz 2", "Quiz Study Guide", "Practice Quiz",
    "Essay programming quiz", "Read Chapter 2 and Write an Essay",
    "Reading Response", "Reading Reflection", "Read Chapter 2 and Write a Response",
    "Code of Conduct", "Thread safety", "Spreadsheet exercise", "Survey",
    "Presentation", "Lab Report", "", "Oral Exam", "Review Homework Quiz",
])
def test_vague_conflicting_and_misleading_titles_remain_unknown(title) -> None:
    assert infer_title_type(title) == "unknown"

# Person network report

Built in memory from fictional appearances. No database and no language service.
A connection is a reviewed phone, vehicle, or case. It is not a finding about a person.

- pass: shared phone and vehicle. case:c1; case:c2; person:a; person:b; phone:9876543210; vehicle:ap31cd4401.
- pass: no extra edge kinds. none.
- pass: hidden district is a count and a district name. {'count': 1, 'districts': [{'name_en': 'Guntur', 'name_te': 'గుంటూరు'}]}.
- pass: hidden people do not flip the widely-shared label. four visible plus hidden: False; five visible: True.
- pass: possible pair is not two connected people. possible_same_person.
- pass: a tight cap keeps the direct link. kept ['person:a', 'phone:9876543210']; omitted 1.

Passed 6 of 6.

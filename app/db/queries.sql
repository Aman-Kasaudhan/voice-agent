-- Tomorrow's schedule by technician.
SELECT t.name AS technician, s.slot, v.id AS visit, c.name AS customer,
       v.appliance, s.status, s.priority, s.reason
FROM schedule s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v      ON v.id = s.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE s.visit_date = CURRENT_DATE + 1 AND s.status <> 'released'
ORDER BY t.name, s.slot;

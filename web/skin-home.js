function setupSkinHome() {
  const params = new URLSearchParams(location.search);
  if (params.get('scene') === 'clinic') openClinicInterior();
  const legacy = params.get('view');
  if (legacy === 'detect' || legacy === 'records') location.replace('./' + legacy + '/?from=island');
}

function table = user_ember_palette(paletteFile)
% Read the shared JSON anchors; sample sRGB at j/255.
p = jsondecode(fileread(paletteFile));
a = p.sequential.user_ember_v1;
if isstring(a), a = cellstr(a); end
rgb = zeros(numel(a),3);
for i=1:numel(a)
    s=char(a{i});
    for k=1:3, rgb(i,k)=hex2dec(s(2*k:2*k+1))/255; end
end
table = interp1(linspace(0,1,numel(a)),rgb,linspace(0,1,256),'linear');
end
